import type { NextConfig } from "next";
import path from "path";

const nextConfig: NextConfig = {
  // Pin the workspace root to this folder so Turbopack resolves modules
  // (e.g. tailwindcss) from frontend/node_modules and not from a parent dir.
  turbopack: {
    root: path.resolve(__dirname),
  },
};

export default nextConfig;
