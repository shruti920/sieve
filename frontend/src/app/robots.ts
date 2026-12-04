import type { MetadataRoute } from "next";
import { SITE_URL } from "@/lib/site";

// Public pages are open to crawlers; a visitor's own profile and the API are not.
export default function robots(): MetadataRoute.Robots {
  return {
    rules: [{ userAgent: "*", allow: "/", disallow: ["/profile", "/api/"] }],
    sitemap: `${SITE_URL}/sitemap.xml`,
    host: SITE_URL,
  };
}
