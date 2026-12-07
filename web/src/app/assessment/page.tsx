"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Loading, fmt, useApiData } from "@/components/ui-bits";
import { canAny, useSession } from "@/lib/session";

type Q = { id: string; duty: string; ref: string; text: string; module: string };
const ANSWERS = ["yes", "partial", "no", "na"] as const;

export default function Assessment() {
  const s = useSession();
  const router = useRouter();
  const [qs, error] = useApiData<Q[]>("/readiness/questions");
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState<string | null>(null);
  const [lastAt, setLastAt] = useState<string | null>(null);
  const { api } = s;
  const allowed = canAny(s, "owner", "dpo");
  useEffect(() => {  // start from the last saved answers; 404 means there is none yet
    if (!allowed) return;
    api<{ answers: Record<string, string>; created_at: string }>("/readiness/assessments/latest")
      .then((a) => { setAnswers(a.answers); setLastAt(a.created_at); }, () => {});
  }, [api, allowed]);
  if (!qs) return <Loading error={error} />;
  const complete = qs.every((q) => answers[q.id]);

  async function submit() {
    try {
      const r = await s.api<{ score: number }>("/readiness/assessments", { method: "POST", body: JSON.stringify({ answers }) });
      setMsg(`Saved. Self-assessed score: ${r.score}/100.`);
      setTimeout(() => router.push("/"), 800);
    } catch (e) { setMsg((e as Error).message); }
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">DPDP readiness assessment</h1>
      <p className="text-sm text-muted-foreground">One question per legal duty. Where the platform has its own evidence, the dashboard uses that instead of your answer.</p>
      {lastAt && <p className="text-sm" data-testid="prefilled">Answers from your last assessment ({fmt(lastAt)}) are filled in; change what has moved on.</p>}
      {qs.map((q, i) => (
        <Card key={q.id}>
          <CardHeader><CardTitle className="text-base">{i + 1}. {q.duty} <span className="text-xs font-normal text-muted-foreground">{q.ref}</span></CardTitle></CardHeader>
          <CardContent className="space-y-3">
            <p className="text-sm">{q.text}</p>
            <div className="flex gap-2" role="radiogroup" aria-label={q.duty}>
              {ANSWERS.map((a) => (
                <Button key={a} size="sm" variant={answers[q.id] === a ? "default" : "outline"} disabled={!allowed}
                        role="radio" aria-checked={answers[q.id] === a} data-testid={`answer-${q.id}-${a}`}
                        onClick={() => setAnswers({ ...answers, [q.id]: a })}>
                  {a === "na" ? "not applicable" : a}
                </Button>
              ))}
            </div>
          </CardContent>
        </Card>
      ))}
      {allowed
        ? <Button disabled={!complete} onClick={submit}>Save assessment</Button>
        : <p className="text-sm text-muted-foreground">Only an Owner or DPO can submit the assessment.</p>}
      {msg && <p className="text-sm" role="status">{msg}</p>}
    </div>
  );
}
