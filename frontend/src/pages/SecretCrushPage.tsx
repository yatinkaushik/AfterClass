import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Heart, HeartHandshake, LockKeyhole, Plus, Trash2, X } from "lucide-react";
import { apiFetch } from "@/lib/api";
import type { Profile, SecretCrushItem } from "@/types/api";
import "@/styles/secret-crush.css";

const crushKey = ["secret-crushes"];
const slotNumbers = [1, 2, 3, 4, 5];
type CrushDialog = { kind: "add" } | { kind: "reveal"; entry: SecretCrushItem; celebrate: boolean };

export function SecretCrushPage() {
  const navigate = useNavigate();
  const client = useQueryClient();
  const dialog = useRef<HTMLDialogElement>(null);
  const title = useRef<HTMLHeadingElement>(null);
  const listTitle = useRef<HTMLHeadingElement>(null);
  const field = useRef<HTMLInputElement>(null);
  const inFlight = useRef(false);
  const [panel, setPanel] = useState<CrushDialog | null>(null);
  const [name, setName] = useState("");
  const [choices, setChoices] = useState<{user_id: number; display_name: string; department?: string; photo?: string}[]>([]);
  const [selected, setSelected] = useState<number>();
  const [pending, setPending] = useState(false);
  const [inputError, setInputError] = useState("");
  const [pageError, setPageError] = useState("");
  const [status, setStatus] = useState("");

  const profile = useQuery({
    queryKey: ["me"],
    queryFn: () => apiFetch<Profile>("/api/v1/profile/me"),
  });
  const slots = useQuery({
    queryKey: crushKey,
    queryFn: () => apiFetch<SecretCrushItem[]>("/api/v1/secret-crush"),
    refetchOnMount: "always",
  });
  const entries = slots.data ?? [];
  const optedIn = Boolean(profile.data?.secret_crush_opt_in);
  const hidden = profile.data?.is_incognito || profile.data?.is_paused;
  const canAdd = optedIn && entries.length < slotNumbers.length && !pending;

  useEffect(() => {
    if (!panel || !dialog.current) return;
    if (!dialog.current.open) dialog.current.showModal();
    if (panel.kind === "add") field.current?.focus();
    else title.current?.focus();
  }, [panel]);

  function openAdd() {
    setName("");
    setChoices([]);
    setSelected(undefined);
    setInputError("");
    setPanel({ kind: "add" });
  }

  async function mutate(action: () => Promise<void>, report: (message: string) => void) {
    if (inFlight.current) return;
    inFlight.current = true;
    setPending(true);
    setStatus("");
    try {
      await action();
    } catch (error) {
      report(error instanceof Error ? error.message : "Something went wrong. Please try again.");
    } finally {
      inFlight.current = false;
      setPending(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current) return;
    const display_name = name.trim();
    setInputError("");
    if (display_name.length < 2 || display_name.includes("@")) {
      setInputError("Enter a display name.");
      return;
    }
    void mutate(async () => {
      if (!selected) {
        const matches = await apiFetch<typeof choices>("/api/v1/secret-crush/choices", {
          method: "POST", body: JSON.stringify({ display_name }),
        });
        if (matches.length) {
          setChoices(matches);
          setInputError("Choose the person you mean.");
          return;
        }
      }
      const entry = await apiFetch<SecretCrushItem>("/api/v1/secret-crush", {
        method: "POST",
        body: JSON.stringify({ display_name, user_id: selected }),
      });
      client.setQueryData<SecretCrushItem[]>(crushKey, (saved = []) =>
        [...saved.filter((item) => item.id !== entry.id), entry]
      );
      void client.invalidateQueries({ queryKey: crushKey });
      if (entry.is_revealed) void client.invalidateQueries({ queryKey: ["matches"] });
      if (entry.new_reveal && entry.matched_user && entry.match_id) {
        setPanel({ kind: "reveal", entry, celebrate: true });
      } else {
        dialog.current?.close();
        setStatus(entry.is_revealed ? "Your mutual crush is in your list." : "Name saved privately.");
        listTitle.current?.focus({ preventScroll: true });
      }
    }, setInputError);
  }

  function remove(entry: SecretCrushItem) {
    setPageError("");
    void mutate(async () => {
      await apiFetch(`/api/v1/secret-crush/${entry.id}`, { method: "DELETE" });
      client.setQueryData<SecretCrushItem[]>(crushKey, (saved = []) => saved.filter((item) => item.id !== entry.id));
      void client.invalidateQueries({ queryKey: crushKey });
      setStatus("Crush removed from your list.");
      listTitle.current?.focus({ preventScroll: true });
    }, setPageError);
  }

  function viewReveal(id: number) {
    setPageError("");
    void mutate(async () => {
      const refreshed = await slots.refetch({ throwOnError: true });
      const entry = refreshed.data?.find((crush) => crush.id === id);
      if (entry?.matched_user && entry.match_id && entry.is_revealed) {
        setPanel({ kind: "reveal", entry, celebrate: false });
      } else {
        setStatus("This reveal is no longer available.");
      }
    }, setPageError);
  }

  return (
    <div className="secret-crush">
      <section className="crush-intro" aria-labelledby="crush-title">
        <div className="crush-emblem" aria-hidden="true"><Heart className="crush-emblem-back" /><Heart className="crush-emblem-front" /></div>
        <h1 id="crush-title">Secret Crush</h1>
        <p className="crush-tagline">Some things are better mutual.</p>
        <p>Add up to five people you know by display name. If you both add each other and are eligible, AfterClass reveals the match and opens a chat.</p>
        <div className="crush-private"><LockKeyhole size={16} aria-hidden="true" /> Unmatched crushes stay private.</div>
        {hidden && optedIn && <p className="crush-setting">Reveals are paused while you use Incognito or Pause Discovery. <Link to="/profile">Profile settings</Link></p>}
      </section>

      <section className="crush-slots" aria-labelledby="slots-title">
        <div className="crush-slots-heading">
          <h2 id="slots-title" ref={listTitle} tabIndex={-1}>Your private list</h2>
          {slots.isSuccess && <p>{Math.max(0, slotNumbers.length - entries.length)} of 5 available</p>}
        </div>
        {(slots.isPending || profile.isPending) && <p className="crush-message" role="status">Loading your private list…</p>}
        {(slots.isError || profile.isError) && (
          <div className="crush-message" role="alert">
            We couldn’t load your private list.
            <button className="crush-link" type="button" onClick={() => { void slots.refetch(); void profile.refetch(); }}>Try again</button>
          </div>
        )}
        {slots.isSuccess && profile.isSuccess && (
          <>
            {!optedIn && <p className="crush-message">Secret Crush is turned off. <Link to="/profile">Manage privacy settings</Link></p>}
            <ol className="crush-list" aria-label="Five crush slots">
              {slotNumbers.map((number) => {
                const entry = entries[number - 1];
                const mutual = entry?.is_revealed && entry.matched_user && entry.match_id;
                return (
                  <li key={entry?.id ? `entry-${entry.id}` : `empty-${number}`} className={`crush-slot ${entry ? mutual ? "crush-slot-mutual" : "crush-slot-filled" : "crush-slot-empty"}`}>
                    <span className="crush-index" aria-hidden="true">{String(number).padStart(2, "0")}</span>
                    {entry ? (
                      <>
                        <div className="crush-slot-icon" aria-hidden="true">
                          {mutual && entry.matched_user?.photo_url
                            ? <img src={entry.matched_user.photo_url} alt="" />
                            : mutual ? <HeartHandshake size={19} /> : <LockKeyhole size={17} />}
                        </div>
                        <div className="crush-slot-copy">
                          <strong>{entry.display_name}</strong>
                          <span>{mutual ? `Mutual Reveal! ${entry.matched_user?.display_name}` : "Saved privately"}</span>
                        </div>
                        <div className="crush-slot-actions">
                          {mutual && <button type="button" className="crush-link" disabled={pending} onClick={() => viewReveal(entry.id)}>View reveal</button>}
                          <button type="button" className="crush-icon-button" disabled={pending} aria-label={`Remove ${entry.display_name}`} onClick={() => remove(entry)}><Trash2 size={17} aria-hidden="true" /></button>
                        </div>
                      </>
                    ) : optedIn && number === entries.length + 1 ? (
                      <button type="button" className="crush-empty-button" aria-label={`Add a crush to slot ${number}`} disabled={!canAdd} onClick={openAdd}>
                        <span className="crush-slot-icon"><Plus size={18} aria-hidden="true" /></span>
                        <span className="crush-slot-copy"><strong>Add a crush</strong></span>
                        <ArrowRight size={16} aria-hidden="true" />
                      </button>
                    ) : (
                      <div className="crush-empty-placeholder">
                        <span className="crush-slot-icon"><Heart size={15} aria-hidden="true" /></span>
                        <span>Available slot</span>
                      </div>
                    )}
                  </li>
                );
              })}
            </ol>
          </>
        )}
        {pageError && <p className="crush-error" role="alert">{pageError}</p>}
        {status && <p className="crush-status" role="status">{status}</p>}
      </section>

      <dialog ref={dialog} className="crush-dialog" aria-labelledby="crush-dialog-title"
        onCancel={(event) => { if (inFlight.current) event.preventDefault(); }}
        onClose={() => setPanel(null)}>
        <div className="crush-dialog-top">
          <h2 id="crush-dialog-title" ref={title} tabIndex={-1}>{panel?.kind === "reveal" ? "It’s mutual." : "Add a Secret Crush"}</h2>
          <button type="button" className="crush-icon-button" aria-label="Close" disabled={pending} onClick={() => dialog.current?.close()}><X size={20} aria-hidden="true" /></button>
        </div>
        {panel?.kind === "add" && (
          <form className="crush-form" onSubmit={submit} noValidate>
            <p>Use their exact display name. Saving it keeps the entry private and doesn’t confirm an account exists.</p>
            <label htmlFor="crush-name">Display name</label>
            <input id="crush-name" ref={field} value={name} disabled={pending} placeholder="Enter display name" maxLength={80}
              autoComplete="off" autoCapitalize="none" spellCheck={false}
              aria-invalid={Boolean(inputError)} aria-describedby={inputError ? "crush-name-error" : undefined}
              onChange={(event) => { setName(event.target.value); setChoices([]); setSelected(undefined); setInputError(""); }} />
            {choices.map((choice, i) => <button key={choice.user_id} type="button" className="interaction-button"
              aria-pressed={choice.user_id === selected} onClick={() => { setSelected(choice.user_id); setInputError(""); }}>
              {choice.photo && <img src={choice.photo} width={40} alt="" />}
              {choice.display_name} · {choice.department || "Profile " + (i + 1)}
            </button>)}
            {inputError && <p className="crush-error" id="crush-name-error" role="alert">{inputError}</p>}
            <button type="submit" className="crush-button ac-primary" disabled={pending}>
              {pending ? "Saving…" : "Add Secret Crush"} <Heart size={16} aria-hidden="true" />
            </button>
          </form>
        )}
        {panel?.kind === "reveal" && panel.entry.matched_user && (
          <div className="crush-reveal">
            <div className={`crush-reveal-icon ${panel.celebrate ? "crush-celebrate" : ""}`} aria-hidden="true">
              {panel.entry.matched_user.photo_url ? <img src={panel.entry.matched_user.photo_url} alt="" /> : <HeartHandshake size={38} />}
              <Heart className="crush-reveal-heart" size={21} />
            </div>
            <p>You and <strong>{panel.entry.matched_user.display_name}</strong> added each other.</p>
            <button type="button" className="crush-button ac-primary" onClick={() => {
              dialog.current?.close();
              navigate(`/chat/${panel.entry.match_id}`);
            }}>Start a conversation <ArrowRight size={17} aria-hidden="true" /></button>
          </div>
        )}
      </dialog>
    </div>
  );
}
