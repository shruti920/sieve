// One source for the site's name, address and description: page metadata, the share image,
// sitemap.xml, robots.txt, the web manifest and the structured data all read from here.

/** The public address. Set SITE_URL in production (e.g. https://sieve.example.com); on
 *  Vercel the production domain is picked up automatically. Locally it is the dev server. */
export const SITE_URL = (
  process.env.SITE_URL ??
  (process.env.VERCEL_PROJECT_PRODUCTION_URL ? `https://${process.env.VERCEL_PROJECT_PRODUCTION_URL}` : "http://localhost:3001")
).replace(/\/$/, "");

export const SITE_NAME = "Sieve";
export const SITE_TITLE = "Sieve: AI job search agent for interns and freshers in India";
export const SITE_DESCRIPTION =
  "Tell an AI agent what job you want. Sieve reads every open role at 112 companies daily and shows interns and new " +
  "graduates in India the internships and entry-level jobs that fit, with the reason for every match.";
export const KEYWORDS = [
  "AI job search", "AI job agent", "internships in India", "fresher jobs", "entry level jobs India",
  "jobs for new graduates", "2026 batch jobs", "2027 batch internships", "software engineering internship",
  "Bengaluru internships", "remote internships", "job matching",
];
