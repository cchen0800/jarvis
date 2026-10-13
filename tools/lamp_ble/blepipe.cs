// Talk to one Govee lamp bulb (H600B) over Bluetooth from the living room PC.
// A trial tool from 2026-10-12, when Matter turned out too coarse for a
// smooth show (design/LAMPS.md, "Bluetooth to the lamp bulbs").
//
// The bulb takes no plain command. Each link starts with Govee's start-up
// exchange, which gives a key for that link, and every command after it is
// sealed with that key (Handshake and Crypt below). The way was worked out
// by others: github.com/bartekpacia/govee and openHAB's Govee binding.
//
// Build it on the PC with build.ps1 (it needs nothing that Windows lacks).
// Run it with a bulb's Bluetooth address, which is the bulb's Govee id
// without its first two bytes, plus 2:
//
//   blepipe.exe 68EE8F1890C6
//
// It links, runs the start-up exchange, then reads commands on standard
// input, one a line, and prints what the bulb answers:
//
//   c R G B            a colour
//   raw HEX            any command, sealed (33 04 LEVEL, aa 05 01 "what
//                      colour are you", 33 05 0d ff ff ff 0a 8c a 2700 K white)
//   plain HEX          bytes as they are, not sealed (the bulb ignores them)
//   watch SECONDS      ask the bulb its colour 20 times a second, print each change
//   ramp R G B R G B SECONDS RATE   a glide between two colours
//   at HH:MM:SS        wait for a moment on this PC's clock
//   play FILE RATE SECONDS [START] [LEVEL]   a file of colours, round and round
//   glide FILE PERIOD SECONDS START LEVEL RATE   a file that is one round of
//                      the picture; each colour is made for the moment it
//                      is sent. RATE 0 keeps time with the link (see Glide)
//   link               the link's own rhythm
//   fast               ask Windows for a quick link (15 ms a turn)
//   s MS               wait
//   q                  end
//
// One program holds one bulb, and a bulb takes one Bluetooth link at a time.
using System;
using System.Collections.Concurrent;
using System.Diagnostics;
using System.Security.Cryptography;
using System.Threading;
using Windows.Devices.Bluetooth;
using Windows.Devices.Bluetooth.GenericAttributeProfile;
using Windows.Foundation;
using Windows.Storage.Streams;

static class BlePipe
{
    static readonly Guid Service = new Guid("00010203-0405-0607-0809-0a0b0c0d1910");
    static readonly Guid WriteId = new Guid("00010203-0405-0607-0809-0a0b0c0d2b11");
    static readonly Guid NotifyId = new Guid("00010203-0405-0607-0809-0a0b0c0d2b10");
    static readonly byte[] Shared = System.Text.Encoding.ASCII.GetBytes("MakingLifeSmarte");
    static readonly Stopwatch Clock = Stopwatch.StartNew();
    static readonly BlockingCollection<byte[]> Inbox = new BlockingCollection<byte[]>();
    static GattCharacteristic writer;
    static byte[] key;
    static volatile int power = -1, level = -1;
    static int answered;
    static double heardAt;       // when the bulb last answered a colour
    static bool letGo;      // somebody else changed this bulb: send it nothing more
    static string folder;
    static BluetoothLEPreferredConnectionParametersRequest quick;   // kept, or Windows takes the request back

    static void Say(string what)
    {
        Console.WriteLine("{0,7:F2} {1}", Clock.Elapsed.TotalSeconds, what);
        Console.Out.Flush();
    }

    static string Hex(byte[] b) { return BitConverter.ToString(b).Replace("-", "").ToLowerInvariant(); }

    static byte[] Bytes(string hex)
    {
        hex = hex.Replace(" ", "");
        var b = new byte[hex.Length / 2];
        for (int i = 0; i < b.Length; i++) b[i] = Convert.ToByte(hex.Substring(2 * i, 2), 16);
        return b;
    }

    // A command is 20 bytes, and the last one is the XOR of the others.
    static byte[] Packet(params byte[] body)
    {
        var p = new byte[20];
        Array.Copy(body, p, Math.Min(body.Length, 19));
        byte x = 0;
        for (int i = 0; i < 19; i++) x ^= p[i];
        p[19] = x;
        return p;
    }

    static byte[] Rc4(byte[] k, byte[] data, int from, int count)
    {
        var s = new byte[256];
        for (int i = 0; i < 256; i++) s[i] = (byte)i;
        for (int i = 0, j = 0; i < 256; i++)
        {
            j = (j + s[i] + k[i % k.Length]) & 255;
            byte t = s[i]; s[i] = s[j]; s[j] = t;
        }
        var o = new byte[count];
        for (int n = 0, a = 0, b = 0; n < count; n++)
        {
            a = (a + 1) & 255; b = (b + s[a]) & 255;
            byte t = s[a]; s[a] = s[b]; s[b] = t;
            o[n] = (byte)(data[from + n] ^ s[(s[a] + s[b]) & 255]);
        }
        return o;
    }

    // Govee's sealing: the first 16 bytes through AES, the last 4 through RC4,
    // both with the same key.
    static byte[] Crypt(byte[] k, byte[] p, bool seal)
    {
        var o = new byte[20];
        using (var aes = Aes.Create())
        {
            aes.Mode = CipherMode.ECB; aes.Padding = PaddingMode.None; aes.Key = k;
            using (var t = seal ? aes.CreateEncryptor() : aes.CreateDecryptor())
                Array.Copy(t.TransformFinalBlock(p, 0, 16), o, 16);
        }
        Array.Copy(Rc4(k, p, 16, 4), 0, o, 16, 4);
        return o;
    }

    // Windows hands back a promise for each Bluetooth call. Wait for it here.
    static T Wait<T>(IAsyncOperation<T> op)
    {
        var done = new ManualResetEventSlim();
        op.Completed = new AsyncOperationCompletedHandler<T>((o, st) => done.Set());
        done.Wait(20000);
        if (op.Status != AsyncStatus.Completed) throw new Exception("call " + op.Status);
        return op.GetResults();
    }

    static IBuffer Buffer(byte[] b)
    {
        var w = new DataWriter();
        w.WriteBytes(b);
        return w.DetachBuffer();
    }

    static GattCommunicationStatus Write(byte[] frame)
    {
        return Wait(writer.WriteValueAsync(Buffer(frame), GattWriteOption.WriteWithoutResponse));
    }

    static void OnValue(GattCharacteristic c, GattValueChangedEventArgs a)
    {
        var b = new byte[a.CharacteristicValue.Length];
        DataReader.FromBuffer(a.CharacteristicValue).ReadBytes(b);
        var k = key;
        if (k != null && b.Length == 20)
        {
            var o = Crypt(k, b, false);
            if (o[0] == 0xaa && o[1] == 0x01) power = o[2];
            if (o[0] == 0xaa && o[1] == 0x04) level = o[2];
            if (o[0] == 0x33 && o[1] == 0x05) { answered++; heardAt = Clock.Elapsed.TotalSeconds; }
        }
        Inbox.Add(b);
    }

    static byte[] Hear(int ms, byte[] with, string label)
    {
        byte[] b;
        if (!Inbox.TryTake(out b, ms)) { Say(label + ": no answer in " + ms + " ms"); return null; }
        var open = b.Length == 20 && with != null ? Crypt(with, b, false) : null;
        Say(label + ": heard " + Hex(b) + (open != null ? "  opened " + Hex(open) : ""));
        return open ?? b;
    }

    static int Drain()
    {
        int n = 0; byte[] b;
        while (Inbox.TryTake(out b)) n++;
        return n;
    }

    // Wait for the answer that begins with these two bytes. A bulb can say
    // an answer twice, so anything else that comes first is passed over.
    static byte[] Answer(byte a, byte b, byte[] with, string label)
    {
        var until = Clock.ElapsedMilliseconds + 2000;
        while (Clock.ElapsedMilliseconds < until)
        {
            var got = Hear((int)Math.Max(1, until - Clock.ElapsedMilliseconds), with, label);
            if (got != null && got[0] == a && got[1] == b) return got;
        }
        return null;
    }

    static bool Handshake()
    {
        Drain();
        Say("start 1: " + Write(Crypt(Shared, Packet(0xe7, 0x01), true)));
        var one = Answer(0xe7, 0x01, Shared, "start 1");
        if (one == null) return false;
        var k = new byte[16];
        Array.Copy(one, 2, k, 0, 16);
        Say("start 2: " + Write(Crypt(Shared, Packet(0xe7, 0x02), true)));
        if (Answer(0xe7, 0x02, Shared, "start 2") == null) return false;
        key = k;
        Say("key set");
        return true;
    }

    static void Sealed(byte[] body, string label, int wait)
    {
        if (key == null) { Say(label + ": no key yet"); return; }
        var st = Write(Crypt(key, Packet(body), true));
        if (wait > 0) { Say(label + ": " + st); Hear(wait, key, label); }
    }

    [System.Runtime.InteropServices.DllImport("winmm.dll")]
    static extern uint timeBeginPeriod(uint ms);

    static BluetoothLEDevice dev;
    static GattDeviceService svc;
    static GattCharacteristic notifier;
    static ulong addr;

    static void Unlink()
    {
        try { if (notifier != null) notifier.ValueChanged -= OnValue; } catch (Exception) { }
        try { if (svc != null) svc.Dispose(); } catch (Exception) { }
        try { if (dev != null) dev.Dispose(); } catch (Exception) { }
        dev = null; svc = null; notifier = null; writer = null; key = null;
    }

    static bool Link()
    {
        dev = Wait(BluetoothLEDevice.FromBluetoothAddressAsync(addr));
        if (dev == null) { Say("no device"); return false; }
        var sr = Wait(dev.GetGattServicesAsync(BluetoothCacheMode.Uncached));
        foreach (var s in sr.Services) if (s.Uuid == Service) svc = s;
        if (svc == null) { Say("no Govee service: " + sr.Status); return false; }
        var cr = Wait(svc.GetCharacteristicsAsync(BluetoothCacheMode.Uncached));
        foreach (var c in cr.Characteristics)
        {
            if (c.Uuid == WriteId) writer = c;
            if (c.Uuid == NotifyId) notifier = c;
        }
        if (writer == null || notifier == null) { Say("no channel: " + cr.Status); return false; }
        notifier.ValueChanged += OnValue;
        var sub = Wait(notifier.WriteClientCharacteristicConfigurationDescriptorAsync(
            GattClientCharacteristicConfigurationDescriptorValue.Notify));
        Say("linked " + sr.Status + " " + cr.Status + ", answers " + sub + ", " + dev.ConnectionStatus);
        return sub == GattCommunicationStatus.Success;
    }

    // Link and run the start-up exchange, again and again until it holds.
    static bool Up(int tries)
    {
        for (int i = 0; i < tries; i++)
        {
            try
            {
                Unlink();
                if (Link() && Handshake()) return true;
            }
            catch (Exception e) { Say("link: " + e.GetType().Name + " " + e.Message); }
            Thread.Sleep(1500);
        }
        return false;
    }

    static void Colour(byte r, byte g, byte b)
    {
        Write(Crypt(key, Packet(0x33, 0x05, 0x0d, r, g, b), true));
    }

    // Play a file of colours ("R G B" a line) at RATE lines a second, round
    // and round, for SECONDS, from START seconds into the file. The place in
    // the file comes from the clock, so a late colour is skipped and never
    // piles up. Every two seconds the bulb is asked for its power and level:
    // if they are not what this play set, somebody changed the lamp, and the
    // play lets the bulb go. A file named stop.flag beside the program ends
    // the play ("leave" in it: and send nothing more).
    static void Play(string path, double rate, double secs, double start, int holds)
    {
        var rows = System.IO.File.ReadAllLines(path);
        var track = new byte[rows.Length][];
        for (int i = 0; i < rows.Length; i++)
        {
            var p = rows[i].Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries);
            track[i] = new[] { byte.Parse(p[0]), byte.Parse(p[1]), byte.Parse(p[2]) };
        }
        int first = (int)(start * rate), sent = 0, skipped = 0, relinks = 0, last = -1;
        long asked = 0, looked = 0;
        var flag = System.IO.Path.Combine(folder, "stop.flag");
        power = -1; level = -1;
        Drain();
        var t = Stopwatch.StartNew();
        while (t.Elapsed.TotalSeconds < secs)
        {
            int n = (int)(t.Elapsed.TotalSeconds * rate);
            if (n == last) { Thread.Sleep(1); continue; }
            if (last >= 0 && n > last + 1) skipped += n - last - 1;
            last = n;
            var c = track[(first + n) % track.Length];
            try
            {
                Colour(c[0], c[1], c[2]); sent++;
                if (t.ElapsedMilliseconds - asked > 2000)
                {
                    asked = t.ElapsedMilliseconds;
                    if (power == 0 || (level >= 0 && Math.Abs(level - holds) > 1))
                    {
                        Say("play: somebody changed this bulb (power " + power + ", level " + level + "). Letting it go.");
                        letGo = true;
                        break;
                    }
                    Write(Crypt(key, Packet(0xaa, 0x01), true));
                    Write(Crypt(key, Packet(0xaa, 0x04), true));
                    Drain();
                }
            }
            catch (Exception e)
            {
                Say("play: link lost (" + e.GetType().Name + "), linking again");
                relinks++;
                if (!Up(40)) { Say("play: the bulb is gone"); letGo = true; return; }
            }
            if (t.ElapsedMilliseconds - looked > 1000)
            {
                looked = t.ElapsedMilliseconds;
                if (System.IO.File.Exists(flag))
                {
                    string why = "";
                    try { why = System.IO.File.ReadAllText(flag).Trim(); } catch (Exception) { }
                    Say("play: told to stop (" + why + ")");
                    if (why.StartsWith("leave")) letGo = true;
                    break;
                }
            }
            if (sent == 250 || sent % 2500 == 0) Say("play: " + sent + " colours so far, " + skipped + " skipped, " + relinks + " new links, level " + level);
        }
        Thread.Sleep(300);
        Say("play: " + sent + " colours in " + t.Elapsed.TotalSeconds.ToString("F1") + " s, " + skipped + " skipped, " + relinks + " new links");
    }

    // Like Play, for a file that holds one whole round of the picture, PERIOD
    // seconds long. A colour is made for the moment it is sent, between two
    // lines of the file, so the steps are even.
    //
    // RATE 0 keeps time with the link. A Bluetooth link takes what was sent
    // only at its own turns (every 45 ms as Windows sets it up). Colours sent
    // by this PC's clock fall unevenly on those turns: now and then a turn
    // gets two and the light takes a double step. The bulb's answers come at
    // the link's turns, so they say when the turns are, and one colour goes
    // out halfway between two turns, each turn.
    static void Glide(string path, double period, double secs, double start, int holds, double rate)
    {
        var rows = System.IO.File.ReadAllLines(path);
        var track = new double[rows.Length][];
        for (int i = 0; i < rows.Length; i++)
        {
            var p = rows[i].Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries);
            track[i] = new[] { double.Parse(p[0]), double.Parse(p[1]), double.Parse(p[2]) };
        }
        bool timed = rate <= 0;
        double turn = dev.GetConnectionParameters().ConnectionInterval * 1.25 / 1000.0;
        double grid = Clock.Elapsed.TotalSeconds, seen = heardAt, off = 0, offs = 0;
        int marks = 0, every = Math.Max(1, (int)Math.Round(0.045 / turn));
        double asAt = 0;
        int sent = 0, same = 0, relinks = 0;
        answered = 0;
        long asked = 0, looked = 0, slot = -1;
        byte lr = 0, lg = 0, lb = 0;
        var flag = System.IO.Path.Combine(folder, "stop.flag");
        power = -1; level = -1;
        Drain();
        var t = Stopwatch.StartNew();
        while (t.Elapsed.TotalSeconds < secs)
        {
            double now = t.Elapsed.TotalSeconds;
            if (timed)
            {
                double h = heardAt;
                if (h != seen)
                {
                    // An answer: move the guess of where the turns are a little toward it.
                    seen = h;
                    off = ((h - grid) % turn + turn) % turn;
                    if (off > turn / 2) off -= turn;
                    grid += (marks < 8 ? 0.5 : 0.15) * off;
                    offs += Math.Abs(off); marks++;
                }
                // Windows changes the link's rhythm by itself (15 ms at first,
                // 45 ms later). A bulb answers about 25 colours a second and
                // no more, so a colour goes out every 45 ms: each turn of a
                // slow link, each third turn of a quick one.
                double clock = Clock.Elapsed.TotalSeconds;
                if (clock - asAt > 1.0)
                {
                    asAt = clock;
                    double was = turn;
                    turn = dev.GetConnectionParameters().ConnectionInterval * 1.25 / 1000.0;
                    every = Math.Max(1, (int)Math.Round(0.045 / turn));
                    if (Math.Abs(was - turn) > 0.0005) { Say("glide: a turn is now " + (turn * 1000).ToString("F1") + " ms"); marks = 0; }
                }
                long due = (long)Math.Floor((clock - grid) / (turn * every) - 0.5 / every);
                if (due == slot) { Thread.Sleep(1); continue; }
                slot = due;
            }
            else
            {
                long due = (long)(now * rate);
                if (due == slot) { Thread.Sleep(1); continue; }
                slot = due;
            }
            double at = ((start + now) % period) / period * track.Length;
            int i0 = (int)at % track.Length, i1 = (i0 + 1) % track.Length;
            double f = at - Math.Floor(at);
            byte r = (byte)Math.Round(track[i0][0] + (track[i1][0] - track[i0][0]) * f);
            byte g = (byte)Math.Round(track[i0][1] + (track[i1][1] - track[i0][1]) * f);
            byte b = (byte)Math.Round(track[i0][2] + (track[i1][2] - track[i0][2]) * f);
            try
            {
                if (sent > 0 && r == lr && g == lg && b == lb) same++;
                else { Colour(r, g, b); sent++; lr = r; lg = g; lb = b; }
                if (t.ElapsedMilliseconds - asked > 2000)
                {
                    asked = t.ElapsedMilliseconds;
                    if (power == 0 || (level >= 0 && Math.Abs(level - holds) > 1))
                    {
                        Say("glide: somebody changed this bulb (power " + power + ", level " + level + "). Letting it go.");
                        letGo = true;
                        break;
                    }
                    Write(Crypt(key, Packet(0xaa, 0x01), true));
                    Write(Crypt(key, Packet(0xaa, 0x04), true));
                    Drain();
                }
            }
            catch (Exception e)
            {
                Say("glide: link lost (" + e.GetType().Name + "), linking again");
                relinks++;
                if (!Up(40)) { Say("glide: the bulb is gone"); letGo = true; return; }
            }
            if (t.ElapsedMilliseconds - looked > 1000)
            {
                looked = t.ElapsedMilliseconds;
                if (System.IO.File.Exists(flag))
                {
                    string why = "";
                    try { why = System.IO.File.ReadAllText(flag).Trim(); } catch (Exception) { }
                    Say("glide: told to stop (" + why + ")");
                    if (why.StartsWith("leave")) letGo = true;
                    break;
                }
                if (looked < 1100 || looked % 100000 < 1000) Say("glide: " + sent + " colours so far, " + same + " not sent (no change), " + relinks + " new links, level " + level);
            }
        }
        Thread.Sleep(300);
        Say("glide: " + sent + " colours in " + t.Elapsed.TotalSeconds.ToString("F1") + " s, " + answered + " answered, " + same + " not sent (no change), " + relinks + " new links"
            + (timed ? ", a turn is " + (turn * 1000).ToString("F1") + " ms, answers fell " + (marks > 0 ? (offs / marks * 1000).ToString("F1") : "?") + " ms from the guess on average" : ""));
    }

    static int Main(string[] args)
    {
        timeBeginPeriod(1);
        addr = Convert.ToUInt64(args[0], 16);
        folder = AppDomain.CurrentDomain.BaseDirectory;
        if (!Up(6)) { Say("could not reach the bulb"); return 2; }

        string line;
        while ((line = Console.ReadLine()) != null)
        {
            var w = line.Trim().Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries);
            if (w.Length == 0) continue;
            try
            {
                if (w[0] == "q") break;
                else if (letGo && w[0] != "s") Say("skipped (the bulb was let go): " + line);
                else if (w[0] == "s") Thread.Sleep(int.Parse(w[1]));
                else if (w[0] == "hs") Say("start-up exchange: " + (key != null ? "done" : "FAILED"));
                else if (w[0] == "plain")
                {
                    Drain();
                    Say("plain " + w[1] + ": " + Write(Bytes(w[1])));
                    Hear(700, null, "plain");
                }
                else if (w[0] == "raw") { Drain(); Sealed(Bytes(string.Join("", w, 1, w.Length - 1)), "raw " + w[1], 700); }
                else if (w[0] == "c")
                {
                    Drain();
                    Sealed(new byte[] { 0x33, 0x05, 0x0d, byte.Parse(w[1]), byte.Parse(w[2]), byte.Parse(w[3]) }, "colour " + w[1] + "," + w[2] + "," + w[3], 700);
                }
                else if (w[0] == "ramp")
                {
                    double[] a = { double.Parse(w[1]), double.Parse(w[2]), double.Parse(w[3]) };
                    double[] z = { double.Parse(w[4]), double.Parse(w[5]), double.Parse(w[6]) };
                    double secs = double.Parse(w[7]), rate = double.Parse(w[8]);
                    int n = (int)(secs * rate), late = 0;
                    Drain();
                    var t = Stopwatch.StartNew();
                    for (int i = 1; i <= n; i++)
                    {
                        double f = (double)i / n, due = i / rate;
                        double left = due - t.Elapsed.TotalSeconds;
                        if (left > 0) Thread.Sleep((int)(left * 1000)); else if (left < -0.02) late++;
                        Sealed(new byte[] { 0x33, 0x05, 0x0d, (byte)Math.Round(a[0] + (z[0] - a[0]) * f), (byte)Math.Round(a[1] + (z[1] - a[1]) * f), (byte)Math.Round(a[2] + (z[2] - a[2]) * f) }, "", 0);
                    }
                    Thread.Sleep(300);
                    Say("ramp: " + n + " colours in " + t.Elapsed.TotalSeconds.ToString("F2") + " s, " + late + " sent late, " + Drain() + " answers, " + dev.ConnectionStatus);
                }
                else if (w[0] == "watch")
                {
                    // Ask the bulb for its colour again and again, and print each change.
                    double secs = double.Parse(w[1]);
                    int asked = 0, heard = 0, changes = 0;
                    string last = "";
                    var t = Stopwatch.StartNew();
                    while (t.Elapsed.TotalSeconds < secs)
                    {
                        Drain();
                        Write(Crypt(key, Packet(0xaa, 0x05, 0x01), true)); asked++;
                        byte[] b;
                        if (!Inbox.TryTake(out b, 300)) continue;
                        var o = Crypt(key, b, false);
                        if (o[0] != 0xaa || o[1] != 0x05) continue;
                        heard++;
                        string now = o[2].ToString("x2") + " " + o[3] + "," + o[4] + "," + o[5] + (o[2] == 0x0d ? "" : " " + Hex(o));
                        if (now != last) { changes++; Say("  " + t.Elapsed.TotalSeconds.ToString("F3") + " " + now); last = now; }
                    }
                    Say("watch: asked " + asked + ", heard " + heard + ", changes " + changes + " in " + secs + " s");
                }
                else if (w[0] == "at")
                {
                    // Wait for a moment on this PC's clock, so three of these start together.
                    var when = DateTime.Today + TimeSpan.Parse(w[1]);
                    var gap = when - DateTime.Now;
                    while ((when - DateTime.Now).TotalMilliseconds > 1500)
                    {
                        Write(Crypt(key, Packet(0xaa, 0x01), true));
                        Thread.Sleep(1200);
                    }
                    gap = when - DateTime.Now;
                    if (gap.TotalMilliseconds > 0) Thread.Sleep(gap);
                    Say("it is " + DateTime.Now.ToString("HH:mm:ss.fff"));
                }
                else if (w[0] == "play") Play(w[1], double.Parse(w[2]), double.Parse(w[3]), w.Length > 4 ? double.Parse(w[4]) : 0.0, w.Length > 5 ? int.Parse(w[5]) : 100);
                else if (w[0] == "link")
                {
                    var cp = dev.GetConnectionParameters();
                    Say("link: a turn every " + (cp.ConnectionInterval * 1.25).ToString("F2") + " ms, latency " + cp.ConnectionLatency + ", gives up after " + (cp.LinkTimeout * 10) + " ms");
                }
                else if (w[0] == "fast")
                {
                    quick = dev.RequestPreferredConnectionParameters(BluetoothLEPreferredConnectionParameters.ThroughputOptimized);
                    Say("asked for a quick link: " + quick.Status);
                }
                else if (w[0] == "glide") Glide(w[1], double.Parse(w[2]), double.Parse(w[3]), double.Parse(w[4]), int.Parse(w[5]), double.Parse(w[6]));
                else Say("what? " + line);
            }
            catch (Exception e) { Say("error: " + e.GetType().Name + " " + e.Message); }
        }
        Say("end, " + (dev != null ? dev.ConnectionStatus.ToString() : "no link"));
        Unlink();
        return 0;
    }
}
