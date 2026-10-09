// Read-only ambient data, transported by the same forced-command bridge.
// Failures never block the launcher, remote, or lighting queue.
// Where the words stand on a theme made from a picture, as the phone chose:
// {theme id: layout}. Only text in the layout's own grammar is kept
// (design/screensavers/picture.js), because the TV page puts it in an address.
const LAYOUT =
  /^(auto(:\d{1,2})?|(glass|poster|serif|fine|block),(rise|fade|wipe|zoom|type)(,(tl|tc|tr|ml|mc|mr|bl|bc|br|off)){5})$/;
const layouts = (row) =>
  Object.fromEntries(
    Object.entries(row && typeof row === "object" && !Array.isArray(row) ? row : {})
      .filter(([k, v]) => /^\d\d-[a-z0-9-]{1,56}$/.test(k) && typeof v === "string" && LAYOUT.test(v))
      .slice(0, 99),
  );

// The favourite and deleted themes, as the phone's Themes page keeps them:
// two short lists of theme ids. The screensaver walks them with Left and Right.
const themeIds = (list) =>
  (Array.isArray(list) ? list : []).filter((k) => typeof k === "string" && /^\d\d-[a-z0-9-]{1,56}$/.test(k)).slice(0, 99);
const themePrefs = (row) => ({
  favorites: themeIds(row?.favorites),
  deleted: themeIds(row?.deleted),
});

export class Ambient {
  constructor({ bridge, clock = Date.now } = {}) {
    this.bridge = bridge;
    this.clock = clock;
    this.cached = { weather: null, wallpapers: [], music: null, headlines: [], layouts: {}, themePrefs: themePrefs() };
    this.at = 0;
  }
  // One headline's picture, by its place in the list, as a small JPEG data
  // URL from the Mini. Kept by title, so each picture crosses once.
  async photo(index) {
    if (!Number.isInteger(index) || index < 0 || index > 4)
      throw Object.assign(new Error("Invalid story."), { status: 400 });
    const result = await this.bridge.request({ action: "photo", index });
    const title = typeof result?.title === "string" ? result.title : "";
    const src =
      typeof result?.src === "string" &&
      /^data:image\/jpeg;base64,[A-Za-z0-9+/=]+$/.test(result.src) &&
      result.src.length <= 32000
        ? result.src
        : null;
    return { title, src };
  }
  // The next read asks the Mini again. The phone starts the screensaver a
  // moment after it saves a pick or a layout, and that must not wait.
  stale() {
    this.at = 0;
  }
  async snapshot() {
    if (this.at && this.clock() - this.at < 45000)
      return { ...this.cached, available: true };
    if (!this.pending)
      this.pending = (async () => {
        try {
          const result = await this.bridge.request({ action: "ambient" });
          if (!result.ok) throw new Error("Ambient source unavailable");
          this.cached = {
            weather: result.weather || null,
            wallpapers: result.wallpapers || [],
            music: result.music || null,
            headlines: result.headlines || [],
            layouts: layouts(result.layouts),
            themePrefs: themePrefs(result.themePrefs),
          };
          this.at = this.clock();
          return { ...this.cached, available: true };
        } catch {
          return {
            ...this.cached,
            weather: this.cached.weather
              ? { ...this.cached.weather, fresh: false }
              : null,
            music: null,
            available: false,
          };
        } finally {
          this.pending = null;
        }
      })();
    return this.pending;
  }
}
