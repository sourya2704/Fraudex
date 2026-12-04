/**
 * StickerStrip — a playful band under each page header: a "Did you know?"
 * note with a real fraud / invoicing fact, and a few die-cut stickers on the
 * page's theme. Purely decorative apart from the fact (stickers are
 * aria-hidden); styles live in index.css under STICKERS.
 */

import {
  AlertTriangle, BadgeCheck, BadgeIndianRupee, Building2, Clock, Copy, FileSearch, FileText,
  Fingerprint, Flag, Inbox, KeyRound, Lightbulb, Mail, Percent, ScanLine, Scissors, ShieldCheck,
  Sigma, Stamp, TrendingUp, Upload, UserCheck, Users, UserX,
} from "lucide-react";

const PAGES = {
  dashboard: {
    fact: "Organisations lose an estimated 5% of revenue to fraud every year (ACFE Report to the Nations).",
    stickers: [
      { label: "GST 18%", Icon: Percent, tone: "sun" },
      { label: "Red flag", Icon: Flag, tone: "coral" },
      { label: "Verified", Icon: BadgeCheck, tone: "mint" },
      { label: "Audit ready", Icon: FileSearch, tone: "pink" },
    ],
  },
  invoices: {
    fact: "Duplicate invoices are one of the most common payment frauds: same vendor, same number, paid twice.",
    stickers: [
      { label: "INV-0042", Icon: FileText, tone: "peach" },
      { label: "Duplicate?", Icon: Copy, tone: "coral" },
      { label: "Paid twice?", Icon: BadgeIndianRupee, tone: "sun" },
      { label: "Approved", Icon: Stamp, tone: "mint" },
    ],
  },
  upload: {
    fact: "Drop PDFs, JPGs or PNGs, even phone photos of bills. FrauDex reads them with OCR and checks them in seconds.",
    stickers: [
      { label: "Drop PDF", Icon: Upload, tone: "teal" },
      { label: "OCR", Icon: ScanLine, tone: "sun" },
      { label: "Auto-check", Icon: ShieldCheck, tone: "mint" },
      { label: "Bulk 50", Icon: FileText, tone: "pink" },
    ],
  },
  fraud: {
    fact: "An invoice for ₹49,900 when sign-off starts at ₹50,000? Bills split to dodge approval limits are a classic trick.",
    stickers: [
      { label: "Split bill?", Icon: Scissors, tone: "coral" },
      { label: "₹49,999", Icon: BadgeIndianRupee, tone: "sun" },
      { label: "Fake vendor", Icon: UserX, tone: "pink" },
      { label: "Tax tamper", Icon: AlertTriangle, tone: "peach" },
    ],
  },
  analytics: {
    fact: "Benford's law: in genuine financial data about 30% of amounts start with the digit 1. Made-up numbers rarely do.",
    stickers: [
      { label: "Benford 30%", Icon: Sigma, tone: "teal" },
      { label: "Trend", Icon: TrendingUp, tone: "mint" },
      { label: "Outlier 3σ", Icon: AlertTriangle, tone: "coral" },
      { label: "Insights", Icon: Lightbulb, tone: "sun" },
    ],
  },
  vendors: {
    fact: "Shell companies usually have no history. Check a new vendor's GSTIN and bank details before the first payment.",
    stickers: [
      { label: "GSTIN ✓", Icon: Fingerprint, tone: "mint" },
      { label: "New vendor", Icon: Building2, tone: "sun" },
      { label: "Shell co?", Icon: UserX, tone: "coral" },
      { label: "KYC", Icon: UserCheck, tone: "teal" },
    ],
  },
  vendor: {
    fact: "A vendor that suddenly bills 3× its usual amount, or switches GST rate, deserves a second look.",
    stickers: [
      { label: "3× spike", Icon: TrendingUp, tone: "coral" },
      { label: "Usual rate", Icon: Percent, tone: "sun" },
      { label: "History", Icon: Clock, tone: "teal" },
    ],
  },
  invoice: {
    fact: "Every flag links to the policy behind it. The AI explains, a person decides.",
    stickers: [
      { label: "Evidence", Icon: FileSearch, tone: "teal" },
      { label: "Policy cited", Icon: BadgeCheck, tone: "mint" },
      { label: "Your call", Icon: Stamp, tone: "pink" },
    ],
  },
  audit: {
    fact: "Who approved it, when, and why: every decision is logged, so the trail survives any audit.",
    stickers: [
      { label: "Who?", Icon: Users, tone: "pink" },
      { label: "When?", Icon: Clock, tone: "sun" },
      { label: "Signed off", Icon: Stamp, tone: "mint" },
      { label: "Trail", Icon: FileText, tone: "peach" },
    ],
  },
  settings: {
    fact: "Connect your billing inbox and every emailed invoice is checked before anyone opens it.",
    stickers: [
      { label: "Auto-import", Icon: Inbox, tone: "teal" },
      { label: "App password", Icon: KeyRound, tone: "sun" },
      { label: "Team", Icon: Users, tone: "pink" },
      { label: "Alerts", Icon: Mail, tone: "coral" },
    ],
  },
};

// Fixed tilts per position, so stickers look hand-placed but never jump.
const TILTS = [-6, 4, -3, 7];

export default function StickerStrip({ page }) {
  const config = PAGES[page];
  if (!config) return null;
  return (
    <div className="sticker-strip" data-no-tilt>
      <p className="sticker-note">
        <span className="sticker-note__tape" aria-hidden="true" />
        <Lightbulb size={14} className="sticker-note__icon" aria-hidden="true" />
        <span><strong>Did you know?</strong> {config.fact}</span>
      </p>
      <div className="sticker-row" aria-hidden="true">
        {config.stickers.map(({ label, Icon, tone }, i) => (
          <span key={label} className={`sticker sticker--${tone}`}
            style={{ "--tilt": `${TILTS[i % TILTS.length]}deg`, "--delay": `${i * 0.7}s` }}>
            <Icon size={13} strokeWidth={2.4} /> {label}
          </span>
        ))}
      </div>
    </div>
  );
}
