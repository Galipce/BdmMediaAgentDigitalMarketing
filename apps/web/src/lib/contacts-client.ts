/**
 * Contacts client (spec 0015): a brand's contacts, the brands-client shape — never throws on HTTP
 * errors; every change answers with the brand's whole contact list in its order (G-8).
 */
import type { ContactEdit, ContactInput, Contact } from "@bdm/shared";
import { call, json } from "./brands-client";

const base = (ws: string, brand: string) =>
  `/api/workspaces/${encodeURIComponent(ws)}/brands/${encodeURIComponent(brand)}/contacts`;
const one = (ws: string, brand: string, id: string) => `${base(ws, brand)}/${encodeURIComponent(id)}`;

type ContactList = { contacts: Contact[] };

export const contactsApi = {
  add: (ws: string, brand: string, input: ContactInput) => call<ContactList>(base(ws, brand), json("POST", input)),
  edit: (ws: string, brand: string, id: string, input: ContactEdit) =>
    call<ContactList>(one(ws, brand, id), json("PATCH", input)),
  remove: (ws: string, brand: string, id: string) => call<ContactList>(one(ws, brand, id), json("DELETE")),
  makePrimary: (ws: string, brand: string, id: string) => call<ContactList>(`${one(ws, brand, id)}/primary`, json("POST")),
};

export type ContactsApi = typeof contactsApi;
