"use client";

import { useEffect, useState } from "react";
import type { Model } from "./engine";

export type Circuit = { path: string; w: number; h: number; start: [number, number]; turns: Record<string, [number, number]> };
export type Circuits = { events: Record<string, string>; overrides: Record<string, string>; circuits: Record<string, Circuit> };

const cache = new Map<string, Promise<unknown>>();

export function loadJSON<T>(url: string): Promise<T> {
  if (!cache.has(url)) {
    cache.set(url, fetch(url).then((r) => {
      if (!r.ok) throw new Error(`${url}: ${r.status}`);
      return r.json();
    }).catch((e) => {
      cache.delete(url); // let a retry fetch again
      throw e;
    }));
  }
  return cache.get(url) as Promise<T>;
}

export function useJSON<T>(url: string | null): { data: T | null; error: string | null } {
  const [state, setState] = useState<{ data: T | null; error: string | null }>({ data: null, error: null });
  useEffect(() => {
    if (!url) return;
    let live = true;
    loadJSON<T>(url).then((data) => live && setState({ data, error: null }), (e) => live && setState({ data: null, error: String(e) }));
    return () => {
      live = false;
    };
  }, [url]);
  return state;
}

export const useModel = () => useJSON<Model>("/data/model.json");
export const useCircuits = () => useJSON<Circuits>("/data/circuits.json");

export function circuitOf(c: Circuits, season: number, event: string): string | undefined {
  return c.overrides[`${season}|${event}`] ?? c.events[event];
}

export const pct = (p: number) => `${Math.round(p * 100)}%`;

// The live exam ledger is committed to the public repo as it is written; the site reads it from there when configured.
export const EXAM_URL = process.env.NEXT_PUBLIC_EXAM_URL || "/data/exam.json";
export type LiveEntry = { key: string; kind: string; title: string; session_class: string; fact: string; infringement: string; offence: string };
