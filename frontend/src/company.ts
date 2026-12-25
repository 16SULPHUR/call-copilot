// The company's own words, for every page: what its forms and outcomes are called, and what its
// customers have from it. An admin can change them, so nothing in this frontend may name one itself.

import { createContext, useContext } from "react";
import type { Company, Profile } from "./api/backend.ts";
import { words } from "./format.ts";

export const CompanyContext = createContext<Company | null>(null);

export function useCompany(): Company {
  const company = useContext(CompanyContext);
  if (!company) throw new Error("This belongs inside the workspace, which loads the company first");
  return company;
}

// A call may be older than a change in the settings. Then its form or outcome has no name any more,
// and the stored value has to do: "follow_up" becomes "Follow up".
export const formName = (profile: Profile, kind: string) =>
  profile.forms.find((form) => form.kind === kind)?.label ?? words(kind);
export const outcomeName = (profile: Profile, value: string) =>
  profile.outcomes.find((outcome) => outcome.value === value)?.label ?? words(value);
