/** One fixed colour per contestant, so a line keeps its colour whoever else competes.
 *  Checked for colour-blind separation and contrast on the panel background. */
export const CONTESTANT_COLORS: Record<string, string> = {
  rsi: "#338ced", momentum: "#e76624", bollinger: "#00a888", atr: "#d28e05", macd: "#e24d8b", ema: "#0aac23", donchian: "#9887ef",
  gemini_helium: "#338ced", nemotron_ultra: "#e76624", gemini_hydrogen: "#00a888", nemotron_lightning: "#d28e05",
  claude: "#e24d8b", openai: "#0aac23",
  market: "#a3b0be",
};
