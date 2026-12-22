import { createContext, useCallback, useContext, useEffect, useRef, useState, type DependencyList } from "react";
import type { Meta, User } from "./types";

export const AppContext = createContext<{ user: User; meta: Meta } | null>(null);

export function useApp() {
  const value = useContext(AppContext);
  if (!value) throw new Error("useApp needs AppContext");
  return value;
}

export function useLanguageLabel() {
  const { meta } = useApp();
  return (id: string) => meta.languages.find((l) => l.id === id)?.label ?? id;
}

export const errorText = (err: unknown) => (err instanceof Error ? err.message : "Something went wrong");

export function useLoad<T>(load: () => Promise<T>, deps: DependencyList) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const latest = useRef(0);

  // eslint-disable-next-line react-hooks/exhaustive-deps
  const reload = useCallback(async () => {
    const ticket = ++latest.current;
    try {
      const result = await load();
      if (ticket !== latest.current) return;
      setData(result);
      setError(null);
    } catch (err) {
      if (ticket === latest.current) setError(errorText(err));
    }
  }, deps);

  useEffect(() => {
    setData(null);
    setError(null);
    void reload();
    return () => {
      latest.current++;
    };
  }, [reload]);

  return { data, error, reload, setData };
}

/** Runs one action at a time and keeps its error or success message. */
export function useAction() {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function run(name: string, action: () => Promise<string | void>): Promise<boolean> {
    setBusy(name);
    setError(null);
    setNotice(null);
    try {
      setNotice((await action()) ?? null);
      return true;
    } catch (err) {
      setError(errorText(err));
      return false;
    } finally {
      setBusy(null);
    }
  }

  return { busy, error, notice, run };
}

export function useTitle(title: string | undefined) {
  useEffect(() => {
    document.title = title ? `${title} · CodeGrader` : "CodeGrader";
  }, [title]);
}
