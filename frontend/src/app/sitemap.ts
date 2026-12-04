import type { MetadataRoute } from "next";
import { SITE_URL } from "@/lib/site";

// The public pages. Jobs change every day (a fresh ingest each morning), so they say so.
export default function sitemap(): MetadataRoute.Sitemap {
  return [
    { url: `${SITE_URL}/`, changeFrequency: "daily", priority: 1 },
    { url: `${SITE_URL}/jobs`, changeFrequency: "daily", priority: 0.9 },
    { url: `${SITE_URL}/eval`, changeFrequency: "weekly", priority: 0.6 },
  ];
}
