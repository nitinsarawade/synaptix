import path from "node:path";

import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  // Pin file tracing to this package so a lockfile elsewhere on the machine
  // cannot be mistaken for the workspace root.
  outputFileTracingRoot: path.resolve(__dirname),
  // Fonts are resolved from the CSS stack rather than downloaded at build time,
  // so the production build works in offline and restricted CI environments.
  images: {
    remotePatterns: [],
  },
};

export default nextConfig;
