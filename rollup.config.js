import { readFileSync } from "node:fs";
import deckyPlugin from "@decky/rollup";

const { version } = JSON.parse(readFileSync(new URL("./package.json", import.meta.url), "utf8"));
const font = readFileSync(
  new URL("./assets/fonts/AtkinsonHyperlegibleNext-Medium.woff2", import.meta.url),
  "base64",
);
export default deckyPlugin({
  output: {
    intro: `const LUDOGLOT_VERSION = ${JSON.stringify(version)};
const LUDOGLOT_FONT = "url(data:font/woff2;base64,${font})";`,
  },
});
