import type { MetadataRoute } from "next";
import { SITE_DESCRIPTION, SITE_NAME } from "@/lib/site";

// Lets phones add Sieve to the home screen as an app, with its own icon and colours.
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: `${SITE_NAME}: AI job search agent`,
    short_name: SITE_NAME,
    description: SITE_DESCRIPTION,
    start_url: "/jobs",
    display: "standalone",
    background_color: "#09090b",
    theme_color: "#09090b",
    icons: [
      { src: "/icon.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/apple-icon.png", sizes: "180x180", type: "image/png" },
    ],
  };
}
