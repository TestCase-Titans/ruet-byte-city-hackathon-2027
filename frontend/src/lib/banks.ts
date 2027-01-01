// The five banks of Byte City (rulebook §5), with a colour each for tags and charts.

export interface BankInfo {
  id: string;
  name: string;
  prefix: string;
  dot: string;
  tag: string;
  bar: string;
}

export const BANKS: BankInfo[] = [
  { id: "BCB", name: "Byte City Bank", prefix: "BC-", dot: "bg-blue-500", tag: "bg-blue-50 text-blue-700 ring-blue-200", bar: "bg-blue-500" },
  { id: "DOEL", name: "Doel Wallet", prefix: "DW-", dot: "bg-emerald-500", tag: "bg-emerald-50 text-emerald-700 ring-emerald-200", bar: "bg-emerald-500" },
  { id: "NEON", name: "Neon Bank", prefix: "NB-", dot: "bg-fuchsia-500", tag: "bg-fuchsia-50 text-fuchsia-700 ring-fuchsia-200", bar: "bg-fuchsia-500" },
  { id: "OHB", name: "Old Harbour Bank", prefix: "OH-", dot: "bg-cyan-600", tag: "bg-cyan-50 text-cyan-800 ring-cyan-200", bar: "bg-cyan-600" },
  { id: "SKY", name: "Skyline Bank", prefix: "SK-", dot: "bg-orange-500", tag: "bg-orange-50 text-orange-700 ring-orange-200", bar: "bg-orange-500" },
];

const FALLBACK: BankInfo = {
  id: "?",
  name: "Unknown bank",
  prefix: "",
  dot: "bg-slate-400",
  tag: "bg-slate-100 text-slate-700 ring-slate-200",
  bar: "bg-slate-400",
};

export function bankInfo(id: string | null | undefined): BankInfo {
  return BANKS.find((bank) => bank.id === id) ?? { ...FALLBACK, id: id ?? "?", name: id ?? "Unknown bank" };
}

export function bankName(id: string | null | undefined): string {
  return bankInfo(id).name;
}
