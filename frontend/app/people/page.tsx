"use client";

import { RequireUser, useSession } from "@/components/session";
import { Page, Problem } from "@/components/shell";
import { api } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import type { Department, Person } from "@/lib/model";

export default function PeoplePage() {
  return (
    <RequireUser>
      <Page title="People">
        <People />
      </Page>
    </RequireUser>
  );
}

function People() {
  const { user } = useSession();
  const people = useApi<Person[]>("/users");
  const departments = useApi<Department[]>("/departments");
  const { busy, error, run } = useAction();
  const save = (person: Person, value: string) =>
    run(async () => {
      const staff = value !== "citizen" && value !== "admin";
      await api(`/users/${person.id}/role`, {
        method: "PUT",
        json: staff ? { role: "staff", department_id: value } : { role: value },
      });
      await people.reload();
    });
  return (
    <div className="grid gap-4">
      <Problem message={people.error ?? error} />
      <ul className="board divide-y-2 divide-concrete">
        {people.data?.map((person) => (
          <li key={person.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3">
            <span>
              <strong>{person.name}</strong> <span className="text-soft">{person.email}</span>
            </span>
            <select
              aria-label={`What ${person.name} can do`}
              className="rounded-md border-2 border-kerb bg-white px-2 pb-1 pt-1.5"
              disabled={busy || person.id === user?.id}
              value={person.role === "staff" ? (person.department_id ?? "") : person.role}
              onChange={(event) => void save(person, event.target.value)}
            >
              <option value="citizen">Resident</option>
              <option value="admin">Administrator</option>
              <optgroup label="Staff in">
                {departments.data?.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
              </optgroup>
            </select>
          </li>
        ))}
      </ul>
    </div>
  );
}
