import { PromptFields, readPrompts } from "@/components/PromptFields";
import { cloneElement, useEffect, useId, useRef, useState, type FormEvent, type ReactElement } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp, Camera, Check, LockKeyhole, Moon, ShieldCheck, Sun, Trash2, UserRound } from "lucide-react";
import { BrandMark } from "@/components/BrandMark";
import { apiFetch } from "@/lib/api";
import { useFeatures } from "@/lib/features";
import { useAuthStore } from "@/stores/authStore";
import type { OnboardingProfile, PhotoItem, Profile } from "@/types/api";
import "@/styles/onboarding.css";

const steps = [
  ["Welcome", "Settle in."],
  ["Basics", "Start with you."],
  ["Preferences", "Who would you like to meet?"],
  ["Photos", "Put a face to the name."],
  ["Personality", "Give them something to ask about."],
  ["Privacy", "Make yourself comfortable."],
  ["Preview", "Here’s how you’ll show up."],
] as const;

const genderChoices = [
  ["woman", "Women"], ["man", "Men"], ["non_binary", "Non-binary people"],
] as const;
const stepGuidance = [
  "Save and sign out at any step to resume your draft later.",
  "Use the first name or nickname you want other students to see.",
  "Choose who you would like to meet. You can update these preferences later.",
  "Your first photo is the cover. Use the arrows to change the order.",
  "A prompt or interest can give someone an easy way to start a conversation. This step is optional.",
  "Review your visibility settings before opening Discovery.",
  "Review your draft and go back to edit anything before you finish.",
] as const;
const intentions = [
  ["dating", "Dating", "See where a connection goes."],
  ["friends", "Friendship", "Find people to share campus life with."],
  ["activity_partner", "Activities", "Meet someone for your next plan."],
  ["open_to_anything", "Open to anything", "Leave room for a little of everything."],
] as const;
const maxPhotos = 6;
const maxUploadBytes = 8 * 1024 * 1024;
const onboardingQuery = ["onboarding"];

type Errors = Record<string, string>;
type Fields = Record<string, string | boolean | number | string[] | { question: string; answer: string }[] | Profile["music_taste"]>;

function Field({ label, error, children }: {
  label: string;
  error?: string;
  children: ReactElement<{ id?: string; "aria-invalid"?: boolean; "aria-describedby"?: string }>;
}) {
  const id = useId();
  return (
    <div className="landing-field">
      <label htmlFor={id}>{label}</label>
      {cloneElement(children, { id, "aria-invalid": Boolean(error), "aria-describedby": error ? `${id}-error` : undefined })}
      {error && <p className="landing-error" id={`${id}-error`}>{error}</p>}
    </div>
  );
}

function PhotoList({ photos, disabled, onReorder, onRemove, onUpload }: {
  photos: PhotoItem[];
  disabled: boolean;
  onReorder: (index: number, direction: number) => void;
  onRemove: (id: string) => void;
  onUpload: (file: File) => void;
}) {
  const fileInput = useRef<HTMLInputElement>(null);
  return (
    <>
      <p className="onboarding-support">Use recent photos of yourself. Avoid group shots as your first photo and leave out IDs or other personal information. Up to six images, 8 MB each.</p>
      <ul className="onboarding-photos" aria-label="Profile photos">
        {photos.map((photo, index) => (
          <li key={photo.id} className="ac-panel">
            <img src={photo.thumb_url} alt={`Profile photo ${index + 1}`} loading={index === 0 ? "eager" : "lazy"} />
            <p>{index === 0 ? "Cover photo" : `Photo ${index + 1}`}</p>
            <div className="onboarding-photo-controls">
              <button type="button" className="landing-theme" aria-label={`Move photo ${index + 1} earlier`} disabled={disabled || index === 0} onClick={() => onReorder(index, -1)}><ArrowUp aria-hidden="true" size={17} /></button>
              <button type="button" className="landing-theme" aria-label={`Move photo ${index + 1} later`} disabled={disabled || index === photos.length - 1} onClick={() => onReorder(index, 1)}><ArrowDown aria-hidden="true" size={17} /></button>
              <button type="button" className="landing-theme" aria-label={`Remove photo ${index + 1}`} disabled={disabled} onClick={() => onRemove(photo.id)}><Trash2 aria-hidden="true" size={17} /></button>
            </div>
          </li>
        ))}
      </ul>
      <input
        ref={fileInput}
        type="file"
        aria-label="Choose a profile photo"
        accept="image/*"
        hidden
        disabled={disabled || photos.length >= maxPhotos}
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (file) onUpload(file);
        }}
      />
      <button className="landing-button landing-secondary" type="button" disabled={disabled || photos.length >= maxPhotos} onClick={() => fileInput.current?.click()}>
        <Camera aria-hidden="true" size={18} /> Add a photo <span className="onboarding-muted">{photos.length}/{maxPhotos}</span>
      </button>
    </>
  );
}

function PreferenceChoices({ initial, error }: { initial: string[]; error?: string }) {
  const [selected, setSelected] = useState(initial);
  return (
    <fieldset className="onboarding-choice-group">
      <legend>Who would you like to discover?</legend>
      {[["all", "Everyone"], ...genderChoices].map(([value, label]) => (
        <label className="onboarding-choice" key={value}>
          <input type="checkbox" name="interested_in" value={value} checked={selected.includes(value)} onChange={(event) => {
            if (value === "all") {
              setSelected(event.target.checked ? ["all"] : []);
            } else if (event.target.checked) {
              setSelected([...selected.filter((item) => item !== "all"), value]);
            } else {
              setSelected(selected.filter((item) => item !== value));
            }
          }} />
          <span>{label}</span>
        </label>
      ))}
      {error && <p className="landing-error" role="alert">{error}</p>}
    </fieldset>
  );
}

function Preview({ profile, goTo, disabled }: { profile: OnboardingProfile; goTo: (step: number) => void; disabled: boolean }) {
  const fulfilled = [profile.display_name, profile.interested_in.length, profile.photos.length, profile.bio,
    profile.prompts.length, profile.interests.length].filter(Boolean).length;
  const completeness = Math.round(fulfilled / 6 * 100);
  return (
    <>
      <div className="onboarding-completeness">
        <label htmlFor="profile-completeness">Profile completeness</label>
        <strong>{completeness}%</strong>
        <progress id="profile-completeness" value={completeness} max={100} />
      </div>
      <article className="onboarding-profile-preview ac-panel" aria-label="Discovery profile preview">
        {profile.photos[0] ? (
          <img src={profile.photos[0].url} alt={`${profile.display_name}’s cover photo`} />
        ) : (
          <div className="onboarding-photo-placeholder"><UserRound size={48} aria-hidden="true" /></div>
        )}
        <div>
          <h3>{profile.display_name}, {profile.age}</h3>
          <p>{[profile.campus.short_name, profile.show_department && profile.department, !profile.hide_graduation_year && profile.graduation_year].filter(Boolean).join(" · ")}</p>
          <p>{intentions.find(([intent]) => intent === profile.intent)?.[1]}</p>
          {profile.bio && <p>{profile.bio}</p>}
          {profile.prompts.map((prompt) => <p key={prompt.question}><strong>{prompt.question}</strong><br />{prompt.answer}</p>)}
          {profile.interests.length > 0 && <p>{profile.interests.join(" · ")}</p>}
        </div>
      </article>
      {(profile.is_incognito || profile.is_paused) && (
        <p className="onboarding-support">
          {profile.is_paused ? "Your Discovery is paused until you turn it back on." : "In Incognito, you’re visible in Discovery only to students you like."}
        </p>
      )}
      <div className="onboarding-edit" aria-label="Edit previous steps">
        {steps.slice(1, 6).map(([label], index) => (
          <button className="landing-button landing-secondary" key={label} type="button" disabled={disabled}
            onClick={() => goTo(index + 2)}>Edit {label.toLowerCase()}</button>
        ))}
      </div>
    </>
  );
}

function collectFields(step: number, data: FormData, profile: OnboardingProfile, advance: boolean) {
  const value = (key: string) => String(data.get(key) ?? "").trim();
  const checked = (key: string) => data.has(key);
  const list = (key: string, limit: number) => [...new Set(value(key).split(",").map((item) => item.trim()).filter(Boolean))].slice(0, limit);
  const fields: Fields = {};
  const errors: Errors = {};

  if (step === 1) {
    fields.adult_acknowledged = checked("adult");
    if (advance && !fields.adult_acknowledged) errors.adult = "Confirm you are 18 or older and a current student.";
  }
  if (step === 2) {
    fields.display_name = value("display_name");
    fields.gender = value("gender");
    fields.pronouns = value("pronouns");
    fields.department = value("department");
    fields.graduation_year = Number(value("graduation_year"));
    if (fields.display_name.length < 2) errors.display_name = "Enter at least two characters.";
    if (fields.department.length < 2) errors.department = "Enter at least two characters.";
    if (!Number.isInteger(fields.graduation_year) || fields.graduation_year < 2024 || fields.graduation_year > 2035) {
      errors.graduation_year = "Enter a year from 2024 to 2035.";
    }
  }
  if (step === 3) {
    fields.interested_in = data.getAll("interested_in").map(String);
    fields.min_age = Number(value("min_age"));
    fields.max_age = Number(value("max_age"));
    fields.intent = value("intent");
    if (!fields.interested_in.length) errors.interested_in = "Select at least one choice.";
    if (!Number.isInteger(fields.min_age) || fields.min_age < 18 || fields.min_age > 99) errors.min_age = "Enter an age from 18 to 99.";
    if (!Number.isInteger(fields.max_age) || fields.max_age < 18 || fields.max_age > 99) errors.max_age = "Enter an age from 18 to 99.";
    if (!errors.min_age && !errors.max_age && fields.min_age > fields.max_age) errors.max_age = "Maximum age must be at least the minimum age.";
    if (!fields.intent) errors.intent = "Choose what you’re looking for.";
  }
  if (step === 5) {
    fields.bio = value("bio");
    fields.prompts = readPrompts(data);
    fields.interests = list("interests", 12);
    if (data.has("artists")) fields.music_taste = { ...profile.music_taste, artists: list("artists", 12), anthem: value("anthem") };
  }
  if (step === 6) {
    fields.is_incognito = checked("is_incognito");
    fields.is_paused = checked("is_paused");
    fields.show_department = checked("show_department");
    fields.hide_graduation_year = !checked("show_graduation_year");
    fields.secret_crush_opt_in = checked("secret_crush_opt_in");
  }
  return { fields, errors };
}

export function OnboardingPage() {
  const flags = useFeatures();
  const client = useQueryClient();
  const navigate = useNavigate();
  const theme = useAuthStore((state) => state.theme);
  const toggleTheme = useAuthStore((state) => state.toggleTheme);
  const logout = useAuthStore((state) => state.logout);
  const profileQuery = useQuery({
    queryKey: onboardingQuery,
    queryFn: () => apiFetch<OnboardingProfile>("/api/v1/profile/onboarding"),
    gcTime: 0,
  });
  const profile = profileQuery.data;
  const [viewedStep, setViewedStep] = useState<number>();
  const step = viewedStep ?? profile?.step ?? 1;
  const [errors, setErrors] = useState<Errors>({});
  const [failure, setFailure] = useState("");
  const [pendingMessage, setPendingMessage] = useState("");
  const pending = Boolean(pendingMessage);
  const busy = useRef(false);
  const title = useRef<HTMLHeadingElement>(null);
  const headingGuidance = useId();
  const ThemeIcon = theme === "dark" ? Sun : Moon;

  useEffect(() => {
    if (profile) title.current?.focus({ preventScroll: true });
  }, [step, Boolean(profile)]);

  function goTo(next: number) {
    setViewedStep(next);
    setErrors({});
    setFailure("");
    window.scrollTo(0, 0);
  }

  async function run(work: () => Promise<void>, message = "Saving your progress...") {
    if (busy.current) return;
    busy.current = true;
    setPendingMessage(message);
    setFailure("");
    try {
      await work();
    } catch (error) {
      setFailure(error instanceof Error ? error.message : "Something went wrong. Please try again.");
    } finally {
      busy.current = false;
      setPendingMessage("");
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!profile || busy.current) return;
    const action = (event.nativeEvent as SubmitEvent).submitter?.getAttribute("value");
    const advance = action !== "exit";
    const validation = action === "skip-personality" && step === 5
      ? { fields: {}, errors: {} } : collectFields(step, new FormData(event.currentTarget), profile, advance);
    setErrors(validation.errors);
    if (Object.keys(validation.errors).length) {
      const fieldName = Object.keys(validation.errors)[0];
      const field = Array.from(event.currentTarget.elements).find(
        (element): element is HTMLInputElement => element instanceof HTMLInputElement && element.name === fieldName,
      );
      field?.focus();
      return;
    }
    void run(async () => {
      const updated = await apiFetch<OnboardingProfile>("/api/v1/profile/onboarding", {
        method: "PUT",
        body: JSON.stringify({ ...validation.fields, step, advance }),
      });
      client.setQueryData(onboardingQuery, updated);
      if (!advance) {
        await logout();
        navigate("/", { replace: true });
      } else if (updated.onboarding_completed) {
        const { birth_date, step: savedStep, min_age, max_age, ...completedProfile } = updated;
        client.setQueryData(["me"], completedProfile);
        navigate("/discover", { replace: true });
      } else {
        goTo(step + 1);
      }
    });
  }

  function changePhotos(path: string, options: RequestInit) {
    void run(async () => {
      const updated = await apiFetch<Profile>(`/api/v1/profile/photos${path}`, options);
      client.setQueryData<OnboardingProfile>(onboardingQuery, (current) =>
        current ? { ...current, photos: updated.photos } : current
      );
    }, options.method === "POST" ? "Uploading your photo..." : "Updating your photos...");
  }

  const [label, heading] = steps[step - 1];
  return (
    <div className="landing onboarding">
      <header className="onboarding-header">
        <div className="landing-wordmark"><BrandMark className="size-9" /><span>AfterClass</span></div>
        <button type="button" className="landing-theme" onClick={toggleTheme} aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}><ThemeIcon aria-hidden="true" size={18} /></button>
      </header>
      <main className="onboarding-main">
        {profileQuery.isPending && <p role="status">Loading your onboarding…</p>}
        {profileQuery.isError && <div role="alert">We couldn’t load your onboarding. <button type="button" className="landing-inline" onClick={() => void profileQuery.refetch()}>Try again</button></div>}
        {profile && (
          <>
            <div className="onboarding-progress">
              <label htmlFor="onboarding-progress">Step {step} of {steps.length} <span>· {label}</span></label>
              <progress id="onboarding-progress" value={step} max={steps.length} />
            </div>
            <div className="onboarding-heading" key={step}>
              <h1 ref={title} tabIndex={-1} aria-describedby={headingGuidance}>{step === 1 ? `Welcome, ${profile.display_name}.` : heading}</h1>
              <p id={headingGuidance}>{stepGuidance[step - 1]}</p>
            </div>
            {pendingMessage && <p className="onboarding-support" role="status">{pendingMessage}</p>}
            <form noValidate className="onboarding-form" onSubmit={submit} aria-busy={pending}>
              <div className="onboarding-step" key={step}>
                {step === 1 && (
                  <>
                    <div className="onboarding-welcome ac-panel">
                      <div><ShieldCheck aria-hidden="true" size={22} /><p><strong>Campus only</strong>Meet verified students aged 18 and above at {profile.campus.short_name}.</p></div>
                      <div><LockKeyhole aria-hidden="true" size={22} /><p><strong>You decide what to share</strong>Review your visibility before joining Discovery. You can block or report someone from a profile or chat.</p></div>
                    </div>
                    <label className="onboarding-toggle"><input name="adult" type="checkbox" defaultChecked={profile.step > 1} /><span>I am 18 or older and a current student.</span></label>
                    {errors.adult && <p className="landing-error" role="alert">{errors.adult}</p>}
                  </>
                )}
                {step === 2 && (
                  <>
                    <Field label="Display name" error={errors.display_name}><input name="display_name" autoComplete="nickname" maxLength={80} defaultValue={profile.display_name} /></Field>
                    <div className="onboarding-pair">
                      <Field label="Date of birth"><input type="date" value={profile.birth_date} readOnly /></Field>
                      <Field label="Campus"><input value={profile.campus.short_name} readOnly /></Field>
                    </div>
                    <p className="onboarding-support">Your date of birth and campus come from registration. Discovery shows your age.</p>
                    <div className="onboarding-pair">
                      <Field label="Gender"><select name="gender" defaultValue={profile.gender}><option value="woman">Woman</option><option value="man">Man</option><option value="non_binary">Non-binary</option><option value="prefer_not_to_say">Prefer not to say</option></select></Field>
                      <Field label="Pronouns (optional)"><input name="pronouns" maxLength={32} defaultValue={profile.pronouns ?? ""} placeholder="e.g. she/her" /></Field>
                    </div>
                    <div className="onboarding-pair">
                      <Field label="Department" error={errors.department}><input name="department" maxLength={80} defaultValue={profile.department} /></Field>
                      <Field label="Graduation year" error={errors.graduation_year}><input name="graduation_year" type="number" inputMode="numeric" min={2024} max={2035} defaultValue={profile.graduation_year} /></Field>
                    </div>
                  </>
                )}
                {step === 3 && (
                  <>
                    <PreferenceChoices initial={profile.interested_in} error={errors.interested_in} />
                    <div className="onboarding-pair">
                      <Field label="Minimum age" error={errors.min_age}><input type="number" inputMode="numeric" min={18} max={99} name="min_age" defaultValue={profile.min_age} /></Field>
                      <Field label="Maximum age" error={errors.max_age}><input type="number" inputMode="numeric" min={18} max={99} name="max_age" defaultValue={profile.max_age} /></Field>
                    </div>
                    <fieldset className="onboarding-choice-group">
                      <legend>What are you looking for?</legend>
                      {intentions.map(([value, text, description]) => (
                        <label className="onboarding-choice onboarding-intent" key={value}>
                          <input type="radio" name="intent" value={value} defaultChecked={profile.intent === value} /><span><strong>{text}</strong><small>{description}</small></span>
                        </label>
                      ))}
                      {errors.intent && <p className="landing-error" role="alert">{errors.intent}</p>}
                    </fieldset>
                  </>
                )}
                {step === 4 && (
                  <PhotoList
                    photos={profile.photos}
                    disabled={pending}
                    onUpload={(file) => {
                      if (file.size > maxUploadBytes) {
                        setFailure("This image exceeds 8 MB. Choose a smaller photo.");
                        return;
                      }
                      const body = new FormData();
                      body.set("file", file);
                      changePhotos("", { method: "POST", body });
                    }}
                    onRemove={(id) => changePhotos(`/${encodeURIComponent(id)}`, { method: "DELETE" })}
                    onReorder={(index, direction) => {
                      const photoIds = profile.photos.map((photo) => photo.id);
                      const [id] = photoIds.splice(index, 1);
                      photoIds.splice(index + direction, 0, id);
                      changePhotos("/order", { method: "PUT", body: JSON.stringify({ photo_ids: photoIds }) });
                    }}
                  />
                )}
                {step === 5 && (
                  <>
                    <p className="onboarding-support">Share what feels right. You can leave any of these fields blank.</p>
                    <Field label="Short bio"><textarea name="bio" rows={3} maxLength={500} defaultValue={profile.bio} placeholder="A little about you" /></Field>
                    <PromptFields initial={profile.prompts} />
                    <Field label="Interests and hobbies"><input name="interests" maxLength={300} defaultValue={profile.interests.join(", ")} placeholder="Badminton, sketching, filter coffee" /></Field>
                    <p className="onboarding-support">Separate interests with commas. You can add up to 12.</p>
                    {flags.music_chemistry && <details className="onboarding-optional" open={Boolean(profile.music_taste.artists.length || profile.music_taste.anthem)}>
                      <summary>Music preferences (optional)</summary>
                      <Field label="Favourite artists"><input name="artists" maxLength={300} defaultValue={profile.music_taste.artists.join(", ")} /></Field>
                      <Field label="Your anthem"><input name="anthem" maxLength={160} defaultValue={profile.music_taste.anthem} /></Field>
                    </details>}
                  </>
                )}
                {step === 6 && (
                  <>
                    <p className="onboarding-support">Discovery shows your profile to eligible students on your campus. Choose what they can see.</p>
                    {([
                      ["is_incognito", "Go Incognito", "Only students you like can see you in Discovery.", profile.is_incognito],
                      ["is_paused", "Pause Discovery", "Hide your profile and pause browsing until you turn it back on.", profile.is_paused],
                      ["show_department", "Show my department", "Include your department on Discovery cards.", profile.show_department],
                      ["show_graduation_year", "Show my graduation year", "Include your graduation year on Discovery cards.", !profile.hide_graduation_year],
                      ["secret_crush_opt_in", "Allow Secret Crush", "Your entries stay private unless you both add each other.", profile.secret_crush_opt_in],
                    ] as const).map(([name, text, description, enabled]) => (
                      <label className="onboarding-toggle" key={name}>
                        <input type="checkbox" name={name} defaultChecked={enabled} />
                        <span><strong>{text}</strong><small>{description}</small></span>
                      </label>
                    ))}
                    <p className="onboarding-support">Use the shield icon in Discovery or chat to block or report someone.</p>
                  </>
                )}
                {step === 7 && <Preview profile={profile} goTo={goTo} disabled={pending} />}
              </div>

              {failure && <p className="landing-alert landing-error" role="alert">{failure}</p>}
              <div className="onboarding-actions">
                {step > 1 && <button className="landing-button landing-secondary" type="button" disabled={pending} onClick={() => goTo(step - 1)}><ArrowLeft aria-hidden="true" size={17} /> Back</button>}
                <button className="landing-button ac-primary" type="submit" value="continue" disabled={pending}>
                  {step === steps.length ? "Enter Discovery" : "Continue"} {step === steps.length ? <Check aria-hidden="true" size={17} /> : <ArrowRight aria-hidden="true" size={17} />}
                </button>
                {step === 5 && <button className="landing-button landing-secondary" type="submit"
                  value="skip-personality" disabled={pending}>Add these later</button>}
              </div>
              <button className="landing-inline onboarding-exit" type="submit" value="exit" disabled={pending}>Save and sign out</button>
            </form>
          </>
        )}
      </main>
    </div>
  );
}
