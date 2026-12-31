// lampble.exe ADDRESS : hold one lamp bulb over Bluetooth from the living room PC.
//
// A lamp bulb (Govee H600B) can play a small light program by itself, and it
// draws that program far finer than any feed of colours (design/LAMPS.md,
// "A show is a program inside each bulb"). This tool gives a bulb its program
// and starts it at a moment on this PC's clock, so six bulbs move as one.
//
// It reads one command a line on standard input and prints one line for each
// thing that happens. A moment is this PC's clock in milliseconds since 1970.
//
//   fast                  ask Windows for a quick link (a turn every 15 ms)
//   colour R G B          one plain colour. It ends a program.
//   white KELVIN          a plain white
//   level PERCENT         1 to 100
//   load HEX HEX ...      a program, in packets. Sent again until the bulb says it has it.
//   beat AT EVERY UNTIL   start the program at AT, and again every EVERY ms until UNTIL
//                         (EVERY 0: once). A bulb's own clock runs a little fast or slow,
//                         and a start at each round puts it back in step.
//   then                  the lines after this one wait until the start that is due has gone out
//   still                 no more starts
//   read                  ask the bulb what it shows
//   raw HEX               any command, for a person at a keyboard
//   quit
//
// With no start to send and nothing said for two minutes it ends by itself,
// so a bulb is never held by a show that is gone.
//
// A bulb joins a show in two steps. First it gets the loop written from the
// colour it shows now, and one start. A program sent to a bulb does not
// disturb the one it plays, so after "then" it gets the loop written from the
// loop's first colour, with a start at the moment the bulb comes to that
// colour and at every round after it.
//
// colour, white, still and quit are for a bulb that leaves the show: they
// throw away the show's lines that still wait (load, beat, then).
//
// The bulb drops any sealed packet that begins with the byte a5, one packet in
// 256. This tool never sends one: see Sealed and Dodge.
//
// Between commands it asks the bulb what it shows every second and a half.
// That keeps the link, and it is how a change by somebody else is seen: a
// bulb that no longer plays its program gets no more starts ("taken").
using System;
using System.Collections.Concurrent;
using System.Diagnostics;
using System.Security.Cryptography;
using System.Threading;
using Windows.Devices.Bluetooth;
using Windows.Devices.Bluetooth.Advertisement;
using Windows.Devices.Bluetooth.GenericAttributeProfile;
using Windows.Foundation;
using Windows.Storage.Streams;

static class LampBle
{
    static readonly Guid Service = new Guid("00010203-0405-0607-0809-0a0b0c0d1910");
    static readonly Guid WriteId = new Guid("00010203-0405-0607-0809-0a0b0c0d2b11");
    static readonly Guid NotifyId = new Guid("00010203-0405-0607-0809-0a0b0c0d2b10");
    static readonly byte[] Shared = System.Text.Encoding.ASCII.GetBytes("MakingLifeSmarte");
    static readonly byte[] StartPacket = { 0x33, 0x05, 0x04, 0x96, 0x04 };
    const int Fastest = 0xf2;       // above this a program's fade is a flash, and a show never flashes
    const int MaxSteps = 32;
    const double AskEveryMs = 1500;
    const double IdleMs = 120000;   // with no start to send and nothing said for this long, the bulb is let go

    static readonly BlockingCollection<byte[]> Inbox = new BlockingCollection<byte[]>();
    static readonly BlockingCollection<string> Lines = new BlockingCollection<string>();
    static volatile bool inputOver, leaving;
    static bool waitStart;
    static GattCharacteristic writer, notifier;
    static BluetoothLEDevice dev;
    static GattDeviceService svc;
    static BluetoothLEPreferredConnectionParametersRequest quick;   // kept, or Windows takes the request back
    static bool wantQuick;
    static ulong addr;
    static byte[] key;
    static volatile int power = -1, level = -1, mode = -1;
    static volatile string shows = "";
    static volatile int heard;
    static bool linked;
    static string why = "";         // the last step a link got to, said when it fails
    static double lastWrite, lastTry, lastSaid;
    static double beatAt, beatEvery, beatUntil;
    static int beats, strays;
    static bool loaded;

    [System.Runtime.InteropServices.DllImport("winmm.dll")]
    static extern uint timeBeginPeriod(uint ms);
    [System.Runtime.InteropServices.DllImport("kernel32.dll")]
    static extern void GetSystemTimePreciseAsFileTime(out long fileTime);

    // This PC's clock, in milliseconds since 1970, finer than a millisecond.
    static double Now()
    {
        long ft;
        GetSystemTimePreciseAsFileTime(out ft);
        return (ft - 116444736000000000L) / 10000.0;
    }

    static void Say(string what)
    {
        Console.WriteLine("{0:F0} {1}", Now(), what);
        Console.Out.Flush();
    }

    static string Hex(byte[] b) { return BitConverter.ToString(b).Replace("-", "").ToLowerInvariant(); }

    static byte[] Bytes(string hex)
    {
        hex = hex.Replace(" ", "");
        if (hex.Length % 2 != 0) throw new FormatException("an odd number of hex digits");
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

    // The bulb drops a sealed packet whose first byte is a5. Measured 2026-10-13: questions
    // sealed to begin with each of the 256 bytes, and it answered all but that one. The
    // first byte comes out of the sealing, so one packet in 256 is lost, and on that link
    // the same packet is lost every time it is sent. A program is five or six packets:
    // one program in fifty never reached its bulb.
    static bool Drops(byte first) { return first == 0xa5; }

    static void Sum(byte[] p)
    {
        byte x = 0;
        for (int i = 0; i < 19; i++) x ^= p[i];
        p[19] = x;
    }

    // A command, sealed for this link. A command leaves its last bytes empty, and the bulb
    // does not read them (a level, a colour and a start were all taken with one of them
    // set). So when the sealed packet would begin with a5, one empty byte is changed.
    static byte[] Sealed(byte[] body)
    {
        var p = Packet(body);
        var o = Crypt(key, p, true);
        for (int spare = 1; Drops(o[0]) && body.Length <= 15 && spare < 256; spare++)
        {
            p[15] = (byte)spare;
            Sum(p);
            o = Crypt(key, p, true);
        }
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
            if (o[0] == 0xaa && o[1] == 0x05) { mode = o[2]; shows = Hex(o).Substring(4, 12); }
            if (o[0] == 0x33 || o[0] == 0xaa || o[0] == 0xa3) heard++;
        }
        Inbox.Add(b);
    }

    static int Drain()
    {
        int n = 0; byte[] b;
        while (Inbox.TryTake(out b)) n++;
        return n;
    }

    // Wait for the answer that begins with these bytes. A bulb can say an
    // answer twice, so anything else that comes first is passed over.
    static byte[] Answer(byte a, int b, byte[] with, int ms)
    {
        var until = Now() + ms;
        while (Now() < until)
        {
            byte[] got;
            if (!Inbox.TryTake(out got, (int)Math.Max(1, until - Now()))) break;
            if (got.Length != 20) continue;
            var o = Crypt(with, got, false);
            if (o[0] == a && (b < 0 || o[1] == b)) return o;
        }
        return null;
    }

    static bool Handshake()
    {
        Drain();
        Wait(writer.WriteValueAsync(Buffer(Crypt(Shared, Packet(0xe7, 0x01), true)), GattWriteOption.WriteWithoutResponse));
        var one = Answer(0xe7, 0x01, Shared, 2000);
        if (one == null) return false;
        var k = new byte[16];
        Array.Copy(one, 2, k, 0, 16);
        Wait(writer.WriteValueAsync(Buffer(Crypt(Shared, Packet(0xe7, 0x02), true)), GattWriteOption.WriteWithoutResponse));
        if (Answer(0xe7, 0x02, Shared, 2000) == null) return false;
        key = k;
        return true;
    }

    static void Unlink()
    {
        try { if (notifier != null) notifier.ValueChanged -= OnValue; } catch (Exception) { }
        try { if (svc != null) svc.Dispose(); } catch (Exception) { }
        try { if (dev != null) dev.Dispose(); } catch (Exception) { }
        dev = null; svc = null; notifier = null; writer = null; key = null; quick = null; linked = false;
    }

    // Windows can fail to link to a bulb it has not heard lately. Then all six
    // bulbs said "gone" five seconds after a show began, four times since
    // 2026-10-15, with every bulb there and advertising. Listening until the
    // bulb is heard cures it (2026-12-31), so a failed try listens first.
    static bool Hear(int most)
    {
        var there = new ManualResetEventSlim();
        var w = new BluetoothLEAdvertisementWatcher();
        w.ScanningMode = BluetoothLEScanningMode.Active;
        w.Received += (s, e) => { if (e.BluetoothAddress == addr) there.Set(); };
        w.Start();
        bool ok = there.Wait(most);
        w.Stop();
        return ok;
    }

    static bool Link()
    {
        dev = Wait(BluetoothLEDevice.FromBluetoothAddressAsync(addr));
        why = "no device";
        if (dev == null) return false;
        var sr = Wait(dev.GetGattServicesAsync(BluetoothCacheMode.Uncached));
        why = "services " + sr.Status + " " + sr.Services.Count;
        foreach (var s in sr.Services) if (s.Uuid == Service) svc = s;
        if (svc == null) return false;
        var cr = Wait(svc.GetCharacteristicsAsync(BluetoothCacheMode.Uncached));
        foreach (var c in cr.Characteristics)
        {
            if (c.Uuid == WriteId) writer = c;
            if (c.Uuid == NotifyId) notifier = c;
        }
        why = "characteristics " + cr.Status;
        if (writer == null || notifier == null) return false;
        notifier.ValueChanged += OnValue;
        var sub = Wait(notifier.WriteClientCharacteristicConfigurationDescriptorAsync(
            GattClientCharacteristicConfigurationDescriptorValue.Notify));
        why = "notify " + sub;
        return sub == GattCommunicationStatus.Success;
    }

    // Link and run Govee's start-up exchange, which gives the key for this link.
    static bool Up(int tries)
    {
        for (int i = 0; i < tries; i++)
        {
            lastTry = Now();
            try
            {
                Unlink();
                if (Link() && Handshake())
                {
                    linked = true; lastWrite = Now();
                    if (wantQuick) Quick();
                    return true;
                }
            }
            catch (Exception e) { why = e.GetType().Name + " " + e.Message.Split('\n')[0].Trim(); }
            if (i < tries - 1)
            {
                Unlink();
                bool there = Hear(5000);
                Say("retry " + (there ? "heard" : "not-heard") + " after " + why);
                Thread.Sleep(there ? 300 : 1000);
            }
        }
        Unlink();
        return false;
    }

    static void Quick()
    {
        try { quick = dev.RequestPreferredConnectionParameters(BluetoothLEPreferredConnectionParameters.ThroughputOptimized); }
        catch (Exception) { }
    }

    static string Turn()
    {
        try { return (dev.GetConnectionParameters().ConnectionInterval * 1.25).ToString("F1"); }
        catch (Exception) { return "?"; }
    }

    // Two commands 15 ms apart: the bulb drops one. So a command waits until the one
    // before it is 47 ms old. A start does not wait: its moment is the point of it, and
    // nothing else is sent in the fifth of a second before one.
    static void Gap()
    {
        double wait = lastWrite + 47 - Now();
        if (wait > 0) Thread.Sleep((int)Math.Ceiling(wait));
    }

    // One sealed command. False when the link is gone.
    static bool Send(params byte[] body)
    {
        if (!linked) return false;
        try
        {
            var st = Wait(writer.WriteValueAsync(Buffer(Sealed(body)), GattWriteOption.WriteWithoutResponse));
            lastWrite = Now();
            if (st == GattCommunicationStatus.Success) return true;
        }
        catch (Exception) { }
        Say("lost");
        Unlink();
        return false;
    }

    // A program as the bulb is sent it: the first packet says how many packets, then the steps.
    // Refuses one that is not well formed or that would flash. A cut program once made two bulbs flicker.
    static string Fault(string[] w)
    {
        var data = new System.Collections.Generic.List<byte>();
        for (int i = 1; i < w.Length; i++)
        {
            var p = Bytes(w[i]);
            if (p.Length < 3 || p.Length > 19 || p[0] != 0xa3) return "a packet is not a3";
            byte want = (byte)(i == w.Length - 1 && i > 1 ? 0xff : i - 1);
            if (p[1] != want) return "the packets are out of order";
            for (int j = 2; j < p.Length; j++) data.Add(p[j]);
        }
        if (data.Count < 13 || data[0] != 0x01 || data[1] != w.Length - 1 || data[2] != 0x01) return "the head is wrong";
        if (data[3] != 0x93) return "not a program of colour steps";
        int n = data[4];
        if (n < 1 || n > MaxSteps || data.Count != 5 + 8 * n) return "the length does not fit the step count";
        for (int i = 0; i < n; i++)
        {
            int at = 5 + 8 * i;
            if (data[at] != 0xff || data[at + 4] != 0x00) return "a step is not well formed";
            if (data[at + 1] > Fastest) return "a step would flash";
        }
        return null;
    }

    // A program's packets have no empty byte: all 17 are the program. So a packet that
    // the bulb would drop gets one step's level one lower. ff is full and fe is the same
    // light to the eye. Past the program's end, in the last packet, an empty byte is
    // changed, as in a command. The number of packets that were changed.
    static int Dodge(byte[][] packets, int length)
    {
        int changed = 0;
        for (int j = 0; j < packets.Length && key != null; j++)
        {
            var p = packets[j];
            for (int tries = 0; tries < 64 && Drops(Crypt(key, Packet(p), true)[0]); tries++)
            {
                if (tries == 0) changed++;
                // The sealing mixes the packet's first 16 bytes: any one of them changes the first.
                // Byte b of a packet is byte 17 * j + b - 2 of the data. A step's level is the
                // third of its eight bytes, and the first step begins at byte 5.
                int at = -1;
                for (int b = 15; b >= 2 && at < 0; b--)
                {
                    int d = 17 * j + b - 2;
                    if (d >= length || (d >= 5 && (d - 5) % 8 == 2 && p[b] > 0xf0)) at = b;
                }
                if (at < 0) break;
                if (17 * j + at - 2 >= length) p[at]++; else p[at]--;
            }
        }
        return changed;
    }

    static void Load(string[] w)
    {
        var fault = Fault(w);
        if (fault != null) { Say("load-refused " + fault); return; }
        var packets = new byte[w.Length - 1][];
        int length = 0;
        for (int i = 1; i < w.Length; i++)
        {
            var given = Bytes(w[i]);
            packets[i - 1] = new byte[19];
            Array.Copy(given, packets[i - 1], given.Length);
            length += given.Length - 2;
        }
        int changed = Dodge(packets, length);
        // The starts of the program before this one end here. One more of them would
        // begin the new program at the old one's moment.
        beatAt = 0;
        loaded = false;
        int tries = 0;
        while (!loaded && tries < 5 && linked)
        {
            tries++;
            Drain();
            bool sent = true;
            for (int i = 0; i < packets.Length && sent; i++)
            {
                Gap();
                sent = Send(packets[i]);
            }
            // The bulb answers only the last packet. No answer: a packet was lost and the
            // bulb holds a damaged program, so every packet goes again.
            if (sent && Answer(0xa3, -1, key, 700) != null) loaded = true;
            else Thread.Sleep(150);
        }
        Say((loaded ? "loaded tries=" : "load-failed tries=") + tries + (changed > 0 ? " changed=" + changed : ""));
        if (!loaded) beatAt = 0;      // never start a damaged program
    }

    static void Ask(bool colourToo)
    {
        Gap();
        if (colourToo) Send(0xaa, 0x05, 0x01);
        else Send(0xaa, 0x01);
    }

    static void Read()
    {
        power = -1; level = -1; mode = -1; shows = "";
        Drain();
        Gap();
        Send(0xaa, 0x01); Thread.Sleep(60);
        Send(0xaa, 0x04); Thread.Sleep(60);
        Send(0xaa, 0x05, 0x01);
        var until = Now() + 900;
        while (Now() < until && (power < 0 || level < 0 || mode < 0)) Thread.Sleep(10);
        Say("is power=" + power + " level=" + level + " shows=" + shows + " turn=" + Turn());
    }

    static void Beat()
    {
        double asked = beatAt;
        bool ok = loaded && Send(StartPacket);
        double late = Now() - asked;
        beats++;
        if (beatEvery > 0)
        {
            beatAt += beatEvery;
            double now = Now();
            if (beatAt < now) beatAt += Math.Ceiling((now - beatAt) / beatEvery) * beatEvery;
        }
        else beatAt = 0;
        mode = -1; strays = 0;
        if (!ok) Say(loaded ? "start-missed at=" + asked.ToString("F0") : "start-refused no program");
        else if (beats <= 2 || beats % 20 == 0 || late > 25) Say("started at=" + asked.ToString("F0") + " late=" + late.ToString("F1") + " n=" + beats);
    }

    // The next command. While none comes: the starts go out at their moments,
    // the bulb is asked what it shows, and a lost link is made again.
    static string Next()
    {
        bool colourTurn = true;
        while (true)
        {
            double now = Now();
            if (!linked && now - lastTry > 4000)
            {
                if (Up(1)) Say("up again turn=" + Turn());
                continue;
            }
            if (leaving) { leaving = false; waitStart = false; }
            if (beatAt > 0 && beatUntil > 0 && beatAt > beatUntil) { beatAt = 0; lastSaid = now; Say("beat-over n=" + beats); }
            if (beatAt <= 0 && now - lastSaid > IdleMs) { Say("idle"); return null; }
            if (beatAt > 0 && linked && beatAt - now <= 0.3) { Beat(); continue; }
            if (beatAt > 0 && !linked && beatAt < now) Beat();
            if (linked && now - lastWrite > AskEveryMs && (beatAt <= 0 || beatAt - now > 200))
            {
                // A bulb that plays its program reads 04. Twice anything else: somebody set it by hand.
                if (beatAt > 0 && beats > 0 && (power == 0 || (mode >= 0 && mode != 0x04)))
                {
                    strays++;
                    if (strays >= 2) { Say("taken power=" + power + " shows=" + shows); beatAt = 0; }
                }
                else if (mode == 0x04) strays = 0;
                Ask(colourTurn); colourTurn = !colourTurn;
                Drain();
            }
            int wait = 40;
            if (beatAt > 0) wait = (int)Math.Max(0, Math.Min(40, beatAt - now - 1));
            string line;
            if (waitStart && beatAt > 0 && linked)
            {
                // "then": the next line waits for the start that is due.
                if (wait > 0) Thread.Sleep(Math.Min(wait, 10));
                if (inputOver && Lines.Count == 0) return null;
                continue;
            }
            waitStart = false;
            if (Lines.TryTake(out line, wait)) { lastSaid = Now(); return line; }
            if (inputOver && Lines.Count == 0) return null;
        }
    }

    static void Do(string line)
    {
        var w = line.Trim().Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries);
        if (w.Length == 0) return;
        if (w[0] == "fast") { wantQuick = true; if (linked) Quick(); Say("fast " + (quick != null ? quick.Status.ToString() : "no")); }
        else if (w[0] == "still") { beatAt = 0; Say("still"); }
        else if (w[0] == "then") waitStart = true;
        else if (w[0] == "beat")
        {
            beatAt = double.Parse(w[1]); beatEvery = w.Length > 2 ? double.Parse(w[2]) : 0; beatUntil = w.Length > 3 ? double.Parse(w[3]) : 0;
            if (beatEvery != 0 && beatEvery < 500) { beatAt = 0; Say("beat-refused too often"); return; }
            if (!loaded) { beatAt = 0; Say("beat-refused no program"); return; }
            // A round's start that is past already (the program took long to reach the
            // bulb) waits for the next round: a start between rounds is a jump.
            if (beatEvery > 0 && beatAt < Now() - 30) beatAt += Math.Ceiling((Now() - 30 - beatAt) / beatEvery) * beatEvery;
            beats = 0; strays = 0;
            Say("beat at=" + beatAt.ToString("F0") + " every=" + beatEvery.ToString("F1") + " in=" + (beatAt - Now()).ToString("F0"));
        }
        else if (w[0] == "colour") { beatAt = 0; Gap(); Say("colour " + (Send(0x33, 0x05, 0x0d, byte.Parse(w[1]), byte.Parse(w[2]), byte.Parse(w[3])) ? "sent" : "missed")); }
        else if (w[0] == "white")
        {
            int k = int.Parse(w[1]);
            beatAt = 0;
            Gap();
            Say("white " + (Send(0x33, 0x05, 0x0d, 0xff, 0xff, 0xff, (byte)(k >> 8), (byte)(k & 255)) ? "sent" : "missed"));
        }
        else if (w[0] == "level") { Gap(); Say("level " + (Send(0x33, 0x04, (byte)Math.Max(1, Math.Min(100, int.Parse(w[1])))) ? "sent" : "missed")); }
        else if (w[0] == "load") Load(w);
        else if (w[0] == "read") Read();
        else if (w[0] == "raw")
        {
            Drain();
            bool ok = Send(Bytes(string.Join("", w, 1, w.Length - 1)));
            byte[] b; string got = "";
            if (ok && Inbox.TryTake(out b, 700) && b.Length == 20) got = Hex(Crypt(key, b, false));
            Say("raw " + (ok ? "sent" : "missed") + " answer=" + got);
        }
        else Say("what " + w[0]);
    }

    static int Main(string[] args)
    {
        timeBeginPeriod(1);
        if (args.Length < 1) { Console.WriteLine("lampble.exe ADDRESS"); return 1; }
        addr = Convert.ToUInt64(args[0], 16);
        var reader = new Thread(() =>
        {
            string line;
            while ((line = Console.ReadLine()) != null)
            {
                var first = line.TrimStart();
                if (first.StartsWith("quit") || first.StartsWith("still") || first.StartsWith("colour") || first.StartsWith("white"))
                {
                    // The bulb leaves the show: the show's lines that still wait are thrown
                    // away. Its last colour and level stay. (A "quit" once threw them away
                    // too: a bulb played on after the show, and three kept the show's level.)
                    var keep = new System.Collections.Generic.List<string>();
                    string old;
                    while (Lines.TryTake(out old))
                    {
                        var head = old.TrimStart();
                        if (!(head.StartsWith("load") || head.StartsWith("beat") || head.StartsWith("then"))) keep.Add(old);
                    }
                    foreach (var kept in keep) Lines.Add(kept);
                    leaving = true;
                }
                Lines.Add(line);
            }
            inputOver = true;
        });
        reader.IsBackground = true;
        reader.Start();
        if (!Up(4)) { Say("gone"); return 2; }
        lastSaid = Now();
        Say("up turn=" + Turn());
        while (true)
        {
            var line = Next();
            if (line == null || line.Trim() == "quit") break;
            try { Do(line); }
            catch (Exception e) { Say("error " + e.GetType().Name + " " + e.Message.Replace("\r", " ").Replace("\n", " ")); }
        }
        Say("end");
        // The last command is on its way to the bulb. A link that ends at once can take it along.
        double left = lastWrite + 120 - Now();
        if (left > 0) Thread.Sleep((int)left);
        Unlink();
        return 0;
    }
}
