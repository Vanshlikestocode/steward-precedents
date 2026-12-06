import type { Metadata } from "next";
import { Barlow, Barlow_Semi_Condensed, Source_Serif_4 } from "next/font/google";
import { SiteNav } from "@/components/SiteNav";
import "./globals.css";

const barlow = Barlow({ variable: "--font-barlow", subsets: ["latin"], weight: ["400", "500", "700"] });
const barlowCond = Barlow_Semi_Condensed({ variable: "--font-barlow-cond", subsets: ["latin"], weight: ["400", "500", "700"] });
const serif = Source_Serif_4({ variable: "--font-source-serif", subsets: ["latin"], weight: ["400", "600"], style: ["normal", "italic"] });

export const metadata: Metadata = {
  title: "Precedent: what did the stewards do last time?",
  description:
    "A free, public search of Formula One stewards' decisions from the FIA's published documents. Describe what happened and see the closest past cases, what they got, and a predicted penalty with its probability.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${barlow.variable} ${barlowCond.variable} ${serif.variable} h-full antialiased`}>
      <body className="min-h-full">
        <SiteNav />
        {children}
        <footer className="mx-auto max-w-[1440px] px-4 pb-10 pt-6 text-sm text-muted sm:px-6">
          Built from the FIA&apos;s public stewards&apos; decision documents (each case links to its source). Circuit outlines:
          bacinger/f1-circuits (MIT); turn positions are estimated from the outline. Independent and non-commercial; not
          affiliated with the FIA, Formula 1 or any team. Free to use, no sign-up. For race strategy, see{" "}
          <a href="https://stintcast.vercel.app" className="underline underline-offset-4 hover:text-asphalt">Stintcast</a>.
        </footer>
      </body>
    </html>
  );
}
