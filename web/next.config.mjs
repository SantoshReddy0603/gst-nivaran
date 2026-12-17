/** @type {import('next').NextConfig} */
const nextConfig = {
  // names the offline cache, so every build starts a new one
  env: { NEXT_PUBLIC_BUILD: process.env.VERCEL_DEPLOYMENT_ID || Date.now().toString(36) },
};
export default nextConfig;
