// Mirrors the portal payloads in backend/app/portal (plan §9 and R5).

export type Role = "ADMIN" | "OFFICER";

export interface Me {
  user_uid: string;
  email: string;
  role: Role;
  bank: string | null;
  status: string;
  bank_status: string | null;
}

export interface Urgency {
  level: "HIGH" | "MEDIUM" | "LOW";
  why: string;
}

export interface CaseSummary {
  case_uid: string;
  city_case_id: string | null;
  run: { run_uid: string; city_run_id: string | null; source_id: string | null };
  kind: string;
  state: string;
  outcome: string | null;
  victim_bank: string | null;
  banks_involved: string[];
  opened_at_city: string | null;
  closed_at_city: string | null;
  stolen: number;
  frozen_permanent: number;
  urgency: Urgency;
  linked_count: number;
}

export interface Step {
  seq: number;
  city_time: string | null;
  real_time: string | null;
  type: string;
  summary: string;
  reason: string | null;
  basis: string | null;
  evidence: string[];
  alternatives: string[] | null;
  result: string | null;
}

export interface FreezeRow {
  freeze_id: string | null;
  bank: string;
  account_id: string;
  amount: number;
  state: string;
  basis: string | null;
  expires_at: string | null;
}

export interface MoneyNode {
  id: string;
  bank: string;
  role: string;
  s_min: number;
  s_max: number;
}

export interface MoneyEdge {
  from: string;
  to: string;
  tx: string;
  amount: number;
  stolen_min: number;
  stolen_max: number;
}

export interface LinkedCase {
  case_uid: string;
  city_case_id: string | null;
  state: string;
  outcome: string | null;
  shared_accounts: string[];
}

export interface CorrectionRow {
  account_id: string | null;
  says: "NOT_A_MULE" | "IS_A_MULE";
  bank: string;
  reason: string;
  code_verdict: string | null;
  applied_later: boolean;
  created_at: string | null;
}

export interface CaseDetail extends CaseSummary {
  doubts: { text: string; severity: string; resolved: boolean }[];
  money: {
    claimed: number | null;
    stolen_proven: number;
    frozen_permanent: number;
    frozen_temporary: number;
    lost_cash_max: number;
  };
  callers: {
    message_id: string;
    bank: string;
    is_owner: boolean;
    language: string;
    kind: string;
    text: string;
  }[];
  steps: Step[];
  freezes: FreezeRow[];
  money_map: { nodes: MoneyNode[]; edges: MoneyEdge[] };
  linked_cases: LinkedCase[];
  corrections: CorrectionRow[];
  llm_cost_usd: number;
  visibility: "FULL" | "OWN_ACCOUNTS";
}

export interface BankRow {
  bank: string;
  status: string;
  changed_at: string | null;
  approved_officers: number;
}

export interface OfficerRow {
  user_uid: string;
  email: string;
  bank: string;
  status: string;
  created_at: string;
}

export interface Overview {
  runs: {
    run_uid: string;
    city_run_id: string;
    source_id: string;
    state: string;
    status_city: string | null;
    ends_at_city: string | null;
  }[];
  cases_per_bank: Record<string, number>;
  failed_actions: {
    type: string;
    state: string;
    error: string | null;
    account_id: string | null;
    created_at: string;
  }[];
  refused_freezes: { account_id: string; bank: string; state: string; amount: number }[];
  llm_cost_usd_total: number;
}

export interface DocumentRow {
  doc_id: string;
  issuer: string;
  title: string;
  effective: string;
  replaces: string | null;
  format: string;
  standing: string;
}

export interface NoticeRow {
  notice_uid: string;
  bank: string;
  text: string;
  created_at: string;
}
