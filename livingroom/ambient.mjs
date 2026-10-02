// Read-only ambient data, transported by the same forced-command bridge.
// Failures never block the launcher, remote, or lighting queue.
export class Ambient {
  constructor({ bridge, clock = Date.now } = {}) {
    this.bridge = bridge;
    this.clock = clock;
    this.cached = { weather: null, wallpapers: [], music: null, headlines: [] };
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
