const LETTER = 0.5; // The width of a letter, in sizes of its font.
const WIDE_LETTER = 0.6;
const PANEL = { left: 0, top: 0, width: 300, height: 700 };
const LEGIBLE = /Atkinson Hyperlegible Next/;

/** The fonts of a document. The new one arrives, or is refused, when the test says so. */
function fontSet() {
  const arrival = Promise.withResolvers();
  arrival.promise.catch(() => {});
  const listeners = new Set();
  const settle = (loaded) => {
    fonts.loaded = loaded;
    if (loaded) arrival.resolve();
    else arrival.reject(new Error("font refused by the fixture"));
    for (const [type, fn] of listeners) if (type === "loadingdone") fn({ type });
  };
  const fonts = {
    loaded: false,
    asked: [],
    add() {},
    check: () => fonts.loaded,
    load: () => arrival.promise.then(() => fonts.asked),
    ready: arrival.promise.catch(() => {}).then(() => fonts),
    addEventListener: (type, fn) => listeners.add([type, fn]),
    removeEventListener() {},
    arrive: () => settle(true),
    refuse: () => settle(false),
  };
  class FontFace {
    constructor(family, source, descriptors) {
      Object.assign(this, { family, source, descriptors });
      fonts.asked.push(this);
    }
    load() {
      return arrival.promise.then(() => this);
    }
  }
  return { fonts, FontFace };
}

/**
 * Enough of a browser to measure the labels of the overlay: words that wrap, boxes in pixels or
 * in shares of their parent, and transforms. Every letter of a font has the same width.
 */
export function layout(window) {
  const { fonts, FontFace } = fontSet();
  const document = { defaultView: window, fonts };
  Object.assign(window, {
    document,
    FontFace,
    requestAnimationFrame: () => 0,
    cancelAnimationFrame() {},
  });
  const screen = () => ({ left: 0, top: 0, width: window.innerWidth, height: window.innerHeight });

  class Node {
    style = {};
    children = [];
    scrollTop = 0;
    ownerDocument = document;
    /** Like React, touch only the properties that changed since the last drawing. */
    update({ style = {}, children }, parent) {
      for (const key of new Set([...Object.keys(style), ...Object.keys(this.given ?? {})]))
        if (style[key] !== this.given?.[key]) this.style[key] = style[key];
      this.given = style;
      this.text = typeof children === "string" ? children : "";
      this.children = [];
      this.parentElement = parent;
      parent?.children.push(this);
    }
    inherited(name) {
      return this.style[name] ?? this.parentElement?.inherited(name);
    }
    get size() {
      return Number.parseFloat(this.inherited("fontSize") ?? 16);
    }
    long(text) {
      const wide = fonts.loaded && LEGIBLE.test(this.inherited("fontFamily"));
      return text.length * this.size * (wide ? WIDE_LETTER : LETTER);
    }
    get content() {
      const { width } = this.place;
      let lines = 1;
      let used = 0;
      let longest = 0;
      if (this.style.whiteSpace === "nowrap") longest = this.long(this.text);
      else
        for (const word of this.text.split(" ")) {
          const next = this.long(word);
          if (used && used + this.long(" ") + next > width) {
            lines++;
            used = 0;
          }
          used += (used ? this.long(" ") : 0) + next;
          if (next > width && this.style.overflowWrap === "anywhere") {
            lines += Math.ceil(next / width) - 1;
            used = width;
          } else longest = Math.max(longest, next);
        }
      return { width: longest, height: lines * this.size * (this.inherited("lineHeight") ?? 1.2) };
    }
    /** The place of the box in the window before any transform. */
    get place() {
      const { position, inset, left, top, width, height } = this.style;
      const around = position === "fixed" ? screen() : (this.parentElement?.place ?? { ...PANEL });
      const length = (value, whole, automatic) => {
        if (typeof value === "number") return value;
        const n = Number.parseFloat(value);
        return Number.isNaN(n) ? automatic() : /%$/.test(value) ? (n / 100) * whole : n;
      };
      const own = {
        left: around.left + length(left, around.width, () => 0),
        top: around.top + length(top, around.height, () => 0),
        width: length(width, around.width, () =>
          width === "max-content" ? this.long(this.text) : around.width,
        ),
      };
      return Object.defineProperty(own, "height", {
        enumerable: true,
        get: () =>
          length(height, around.height, () =>
            inset === 0 || !this.text ? around.height : this.content.height,
          ),
      });
    }
    get clientWidth() {
      return Math.round(this.place.width);
    }
    get clientHeight() {
      return Math.round(this.place.height);
    }
    get offsetWidth() {
      return this.clientWidth;
    }
    get offsetHeight() {
      return this.clientHeight;
    }
    get scrollWidth() {
      return Math.max(this.clientWidth, Math.round(this.content.width));
    }
    get scrollHeight() {
      return Math.max(this.clientHeight, Math.round(this.content.height));
    }
    get shrunk() {
      const [, axis, n] = /scale(X?)\(([\d.]+)/.exec(this.style.transform ?? "") ?? [];
      const outer = this.parentElement?.shrunk ?? { x: 1, y: 1 };
      return { x: outer.x * Number(n ?? 1), y: outer.y * (axis ? 1 : Number(n ?? 1)) };
    }
    getBoundingClientRect() {
      const { left, top, width, height } = this.place;
      const { x, y } = this.shrunk;
      return { left, top, width: width * x, height: height * y };
    }
    /** All the text is in view, and no word goes out of its label. */
    get whole() {
      return this.scrollWidth <= this.clientWidth && this.scrollHeight <= this.clientHeight;
    }
  }

  let nodes = new Map();
  return {
    fonts,
    /** Give a node to every drawn element, and keep the ones that were already there. */
    mount(elements) {
      const next = new Map();
      for (const { path, props } of elements) {
        if (!path) continue; // A whole menu, already here as the elements it draws.
        const parents = [...next.keys()].filter((key) => path.startsWith(`${key}/`));
        const parent = parents.sort((a, b) => b.length - a.length)[0];
        const node = nodes.get(path) ?? new Node();
        node.update(props, next.get(parent));
        next.set(path, node);
        if (props.ref) props.ref.current = node;
      }
      nodes = next;
    },
    /** The nodes with a text among some drawn elements, by their text. */
    texts: (elements) =>
      new Map(
        elements.map(({ path }) => nodes.get(path)).flatMap((n) => (n?.text ? [[n.text, n]] : [])),
      ),
    styles: (elements) => JSON.stringify(elements.map(({ path }) => nodes.get(path)?.style)),
  };
}
