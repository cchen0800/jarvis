// server.py's _serve_app() substitutes this when it serves the page, the same
// way it does for every other page in web/. Minifiers keep string literals, so
// it survives the build intact. Its own module so api.js and bridge.js can
// both read it without importing each other.
export const TOKEN = '__TOKEN__'
