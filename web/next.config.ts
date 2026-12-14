import type { NextConfig } from "next";

const apiOrigin = process.env.STUDY_API_ORIGIN ?? "http://127.0.0.1:7861";
if (process.env.VERCEL === "1") {
  const url = new URL(apiOrigin);
  if (url.protocol !== "https:" || url.hostname === "localhost" || url.hostname === "127.0.0.1"
      || url.username || url.password || url.pathname !== "/" || url.search || url.hash) {
    throw new Error("Vercel requires STUDY_API_ORIGIN to be a remote HTTPS API origin.");
  }
}
const nextConfig: NextConfig = {
  env: { NEXT_PUBLIC_STUDY_HOSTED_UPLOAD: process.env.VERCEL === "1" ? "1" : "0" },
};

export default nextConfig;
