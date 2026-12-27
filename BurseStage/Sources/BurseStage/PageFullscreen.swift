import WebKit

/// Full screen inside the panel, for a page that asks for it.
///
/// WebKit's own element full screen is off in a WKWebView, so YouTube greyed
/// out its button ("Full screen is unavailable") and the F key did nothing.
/// Chris, 2026-10-02: YouTube "doesn't allow me to go full screen" in the
/// bedroom. Turning WebKit's own on is the wrong fix: it opens a window of its
/// own in a new Space, and the stage is furniture that never leaves its Space
/// (see StageWindow). The panel already covers the TV, so this script answers
/// the page itself: the element is pinned over the whole page and the page is
/// told it is full screen, so YouTube lays its player out to the edges.
/// Escape, or the page's own button, puts it back.
///
/// A user script, not a message handler: the page can still reach nothing of
/// the stage's (see the panel's configuration in BrowserPanel).
enum PageFullscreen {
    @MainActor static func script() -> WKUserScript {
        WKUserScript(source: source, injectionTime: .atDocumentStart, forMainFrameOnly: false)
    }

    static let source = #"""
    (() => {
      if (window.__jarvisFullscreen) return;
      window.__jarvisFullscreen = true;
      const MARK = 'data-jarvis-fullscreen';
      let current = null;
      const style = document.createElement('style');
      style.textContent = `[${MARK}]{position:fixed!important;inset:0!important;left:0!important;top:0!important;
        width:100vw!important;height:100vh!important;max-width:none!important;max-height:none!important;
        margin:0!important;transform:none!important;z-index:2147483647!important;background:#000!important}
        html[${MARK}-on],html[${MARK}-on] body{overflow:hidden!important}`;
      // The real events arrive after the request returns, at the element,
      // and bubble; a page listens for either name.
      const tell = el => setTimeout(() => {
        const at = el && el.isConnected ? el : document;
        for (const name of ['fullscreenchange', 'webkitfullscreenchange'])
          at.dispatchEvent(new Event(name, {bubbles: true, composed: true}));
        window.dispatchEvent(new Event('resize'));
      });
      function enter() {
        const el = this;
        if (!(el instanceof Element)) return Promise.reject(new TypeError('Not an element'));
        if (current !== el || !el.hasAttribute(MARK)) {
          if (current && current !== el) current.removeAttribute(MARK);
          current = el;
          if (!style.isConnected) (document.head || document.documentElement).append(style);
          el.setAttribute(MARK, '');
          document.documentElement.setAttribute(MARK + '-on', '');
          tell(el);
        }
        return Promise.resolve();
      }
      function exit() {
        const el = current;
        if (el) {
          current = null;
          el.removeAttribute(MARK);
          document.documentElement.removeAttribute(MARK + '-on');
          tell(el);
        }
        return Promise.resolve();
      }
      const define = (proto, name, how) => { try { Object.defineProperty(proto, name, {configurable: true, ...how}); } catch (e) {} };
      for (const name of ['requestFullscreen', 'webkitRequestFullscreen', 'webkitRequestFullScreen'])
        define(Element.prototype, name, {writable: true, value: enter});
      for (const name of ['exitFullscreen', 'webkitExitFullscreen', 'webkitCancelFullScreen'])
        define(Document.prototype, name, {writable: true, value: exit});
      for (const name of ['fullscreenEnabled', 'webkitFullscreenEnabled'])
        define(Document.prototype, name, {get: () => true});
      function liveCurrent() {
        if (current && !current.isConnected) {
          current = null;
          document.documentElement.removeAttribute(MARK + '-on');
        }
        return current;
      }
      for (const name of ['fullscreenElement', 'webkitFullscreenElement', 'webkitCurrentFullScreenElement'])
        define(Document.prototype, name, {get: liveCurrent});
      for (const name of ['fullscreen', 'webkitIsFullScreen'])
        define(Document.prototype, name, {get: () => Boolean(liveCurrent())});
      // YouTube picks the event to listen for by asking whether
      // `onfullscreenchange` exists. With full screen off it does not, so
      // YouTube never listened and the press changed nothing on screen.
      for (const proto of [Document.prototype, Element.prototype])
        for (const name of ['onfullscreenchange', 'onfullscreenerror', 'onwebkitfullscreenchange', 'onwebkitfullscreenerror']) {
          if (name in proto) continue;
          const held = new WeakMap();
          define(proto, name, {
            get() { return held.get(this) || null; },
            set(fn) {
              const old = held.get(this);
              if (old) this.removeEventListener(name.slice(2), old);
              held.delete(this);
              if (typeof fn === 'function') { held.set(this, fn); this.addEventListener(name.slice(2), fn); }
            },
          });
        }
      addEventListener('keydown', e => {
        if (e.key !== 'Escape' || !current) return;
        e.stopImmediatePropagation(); e.preventDefault(); exit();
      }, true);
    })();
    """#
}
