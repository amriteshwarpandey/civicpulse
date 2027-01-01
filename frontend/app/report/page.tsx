"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { CityMap } from "@/components/map";
import { RequireUser } from "@/components/session";
import { Page, Problem } from "@/components/shell";
import { api, ApiError } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import type { Categories } from "@/lib/model";
import type { IncidentRow } from "@/lib/types";

export default function ReportPage() {
  return (
    <RequireUser>
      <Page title="Report a fault">
        <Form />
      </Page>
    </RequireUser>
  );
}

function Form() {
  const router = useRouter();
  const categories = useApi<Categories>("/categories");
  const nearby = useApi<IncidentRow[]>("/incidents?limit=200");
  const [photo, setPhoto] = useState<File>();
  const [preview, setPreview] = useState<string>();
  const [pin, setPin] = useState<{ lat: number; lon: number } | null>(null);
  const [focus, setFocus] = useState<{ lat: number; lon: number }>();
  const [category, setCategory] = useState("");
  const [note, setNote] = useState("");
  const [noPlace, setNoPlace] = useState<string>();
  const { busy, error, run } = useAction();

  useEffect(() => {
    if (!photo) return;
    const url = URL.createObjectURL(photo);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [photo]);

  const send = () =>
    run(async () => {
      const form = new FormData();
      form.set("photo", photo!);
      if (pin) {
        form.set("lat", String(pin.lat));
        form.set("lon", String(pin.lon));
      }
      if (category) form.set("category", category);
      form.set("note", note);
      try {
        await api("/reports", { form });
      } catch (problem) {
        if (problem instanceof ApiError && problem.code === "no_location")
          throw new Error("This photo does not say where it was taken. Mark the place on the map.");
        throw problem;
      }
      router.push("/mine");
    });

  const automatic = categories.data?.automatic;
  return (
    <form
      className="board grid gap-7 p-6"
      onSubmit={(event) => {
        event.preventDefault();
        void send();
      }}
    >
      <div className="grid gap-4 sm:grid-cols-[1fr_12rem]">
        <label className="field content-start">
          Photo of the fault
          <input
            required
            type="file"
            accept="image/jpeg,image/png,image/webp"
            onChange={(event) => setPhoto(event.target.files?.[0])}
          />
          <span className="hint">Show the fault and some of the street. We remove hidden data from the photo.</span>
        </label>
        {preview && (
          <img src={preview} alt="Your photo" className="aspect-[4/3] w-full rounded-md object-cover" />
        )}
      </div>

      <fieldset>
        <div className="mb-2 flex flex-wrap items-end justify-between gap-3">
          <div>
            <legend className="font-bold">Where it is</legend>
            <p className="hint">Tap the map. Leave it empty to use the place stored in the photo.</p>
          </div>
          <button
            type="button"
            className="button quiet"
            onClick={() =>
              navigator.geolocation.getCurrentPosition(
                ({ coords }) => {
                  const here = { lat: coords.latitude, lon: coords.longitude };
                  setNoPlace(undefined);
                  setPin(here);
                  setFocus(here);
                },
                () => setNoPlace("Your browser did not share your location. Tap the map instead."),
              )
            }
          >
            Use my location
          </button>
        </div>
        <div className="h-80 overflow-hidden rounded-md">
          {nearby.data && (
            <CityMap
              label="Mark the place of the fault"
              className="h-full"
              start={nearby.data}
              incidents={nearby.data}
              pin={pin}
              onPin={setPin}
              focus={focus}
            />
          )}
        </div>
        <Problem message={noPlace} />
      </fieldset>

      <label className="field">
        What is broken
        <select required={automatic === false} value={category} onChange={(event) => setCategory(event.target.value)}>
          <option value="">{automatic ? "Work it out from the photo" : "Choose one"}</option>
          {categories.data?.categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.label}
            </option>
          ))}
        </select>
      </label>
      <label className="field">
        Anything else we should know
        <textarea rows={2} maxLength={1000} value={note} onChange={(event) => setNote(event.target.value)} />
        <span className="hint">Everyone can read this next to the photo.</span>
      </label>
      <Problem message={error ?? categories.error} />
      <button className="button justify-self-start" disabled={busy}>
        {busy ? "Sending…" : "Send report"}
      </button>
    </form>
  );
}
