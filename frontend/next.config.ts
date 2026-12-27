import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Without these two, `npm run dev` writes orders for AI assistants into an AGENTS.md and asks
  // about upgrades. This project has its own CLAUDE.md.
  agentRules: false,
  experimental: { agentUpgrade: false },
  // The badge of the development server would cover the button "Sign out".
  devIndicators: false,
};

export default nextConfig;
