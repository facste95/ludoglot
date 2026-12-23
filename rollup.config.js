import { readFileSync } from "node:fs";
import deckyPlugin from "@decky/rollup";

const { version } = JSON.parse(readFileSync(new URL("./package.json", import.meta.url), "utf8"));
export default deckyPlugin({
  output: { intro: `const LUDOGLOT_VERSION = ${JSON.stringify(version)};` },
});
