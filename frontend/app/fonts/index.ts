import localFont from "next/font/local";

// Bundled open-license fonts for the Command Deck. The licenses are in this folder.
export const chakra = localFont({
  variable: "--font-chakra",
  display: "swap",
  src: [
    { path: "./chakra-petch-latin-500-normal.woff2", weight: "500" },
    { path: "./chakra-petch-latin-600-normal.woff2", weight: "600" },
    { path: "./chakra-petch-latin-700-normal.woff2", weight: "700" }
  ]
});
export const jetbrains = localFont({
  variable: "--font-jetbrains",
  display: "swap",
  src: [
    { path: "./jetbrains-mono-latin-400-normal.woff2", weight: "400" },
    { path: "./jetbrains-mono-latin-500-normal.woff2", weight: "500" }
  ]
});
export const plex = localFont({
  variable: "--font-plex",
  display: "swap",
  src: [
    { path: "./ibm-plex-sans-latin-400-normal.woff2", weight: "400" },
    { path: "./ibm-plex-sans-latin-500-normal.woff2", weight: "500" },
    { path: "./ibm-plex-sans-latin-600-normal.woff2", weight: "600" }
  ]
});
export const deckFonts = `${chakra.variable} ${jetbrains.variable} ${plex.variable}`;
