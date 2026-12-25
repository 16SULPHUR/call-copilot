// Changing a list without changing the old one. React only notices a change when it gets a new list.

import type { FormField, Profile, ProfileForm } from "../api/backend.ts";

export const replaced = <Item>(list: Item[], index: number, item: Item) =>
  list.map((old, at) => (at === index ? item : old));

export const without = <Item>(list: Item[], index: number) => list.filter((_, at) => at !== index);

/** One place up (-1) or down (1). */
export function moved<Item>(list: Item[], index: number, by: -1 | 1): Item[] {
  const next = [...list];
  const [item] = next.splice(index, 1);
  if (item !== undefined) next.splice(index + by, 0, item);
  return next;
}

// Everything has two names: the label that people read, and the name under which it is stored. The label
// may change at any time. The stored name never does, or the values that were saved under the old one
// would lose their field. While you are still typing the label of something new, it has a stored name
// like "new_1", and `lasting` replaces that just before saving.

const TEMPORARY = /^new_\d+$/;

export function temporaryName(taken: string[]): string {
  let number = 1;
  while (taken.includes(`new_${number}`)) number++;
  return `new_${number}`;
}

/** "Preferred language" becomes "preferred_language". The AI sees this name too, so it has to say
 *  something. */
export function nameFor(label: string, taken: string[]): string {
  const plain = label
    .normalize("NFKD")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^[^a-z]+|_+$/g, "")
    .slice(0, 34);
  const name = plain || "field";
  let free = name;
  for (let number = 2; taken.includes(free); number++) free = `${name}_${number}`;
  return free;
}

/** The same profile, in which nothing has a temporary name any more. */
export function lasting(profile: Profile): Profile {
  const { forms, outcomes, policies } = profile;
  const fieldNames = forms.flatMap((form) => form.fields.map(({ name }) => name));
  return {
    ...profile,
    forms: settle(forms, "kind", "label").map((form) => {
      let { subject } = form;
      const fields = form.fields.map((field) => {
        if (!TEMPORARY.test(field.name)) return { ...field, options: settle(field.options, "value", "label") };
        const name = nameFor(field.label, fieldNames);
        fieldNames.push(name);
        subject = subject.replaceAll(`{${field.name}}`, `{${name}}`);
        return { ...field, name, options: settle(field.options, "value", "label") };
      });
      return { ...form, fields, subject };
    }),
    outcomes: settle(outcomes, "value", "label"),
    policies: settle(policies, "name", "title"),
  };
}

function settle<Key extends string, Label extends string, Item extends Record<Key | Label, string>>(
  list: Item[],
  key: Key,
  label: Label,
): Item[] {
  const taken = list.map((item) => item[key] as string);
  return list.map((item) => {
    if (!TEMPORARY.test(item[key])) return item;
    const name = nameFor(item[label], taken);
    taken.push(name);
    return { ...item, [key]: name };
  });
}

// In the title of a request, "{product}" stands for what is in that field. People see and type the
// label of the field instead.

export const withLabels = ({ subject, fields }: ProfileForm) =>
  subject.replace(/\{(\w+)\}/g, (blank, name) => {
    const label = fields.find((field) => field.name === name)?.label;
    return label ? `{${label}}` : blank;
  });

export const withNames = (text: string, fields: FormField[]) =>
  text.replace(/\{([^{}]+)\}/g, (blank, label: string) => {
    const same = (field: FormField) => field.label.toLowerCase() === label.trim().toLowerCase();
    const name = fields.find(same)?.name;
    return name ? `{${name}}` : blank;
  });
