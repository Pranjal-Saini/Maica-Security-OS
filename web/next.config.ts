import type { NextConfig } from "next";

// Static export: the dashboard is a client-side app served from S3/CloudFront (or any static host).
// cacheComponents and partialPrefetching are not supported with output: "export".
const nextConfig: NextConfig = {
  output: "export",
  trailingSlash: true, // emits route/index.html so any static host serves it without rewrites
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
