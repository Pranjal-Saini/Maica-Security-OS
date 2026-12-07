"use client";
import Link from "next/link";
import { Card, CardContent } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Loading, Status, fmt, useApiData } from "@/components/ui-bits";

type Case = { id: string; kind: string; status: string; requester: string; created_at: string; due_at: string | null; overdue: boolean };

export default function Requests() {
  const [cases, error] = useApiData<Case[]>("/cases");
  if (!cases) return <Loading error={error} />;
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Rights requests and grievances</h1>
      <Card><CardContent>
        {cases.length === 0 ? <p className="py-4 text-muted-foreground">No verified requests yet.</p> : (
          <Table>
            <TableHeader><TableRow><TableHead>Request</TableHead><TableHead>From</TableHead><TableHead>Status</TableHead><TableHead>Due</TableHead></TableRow></TableHeader>
            <TableBody>
              {cases.map((c) => (
                <TableRow key={c.id}>
                  <TableCell><Link prefetch={false} className="underline" href={`/requests/view?id=${c.id}`}>{c.kind}</Link>
                    <div className="text-xs text-muted-foreground">received {fmt(c.created_at)}</div></TableCell>
                  <TableCell>{c.requester}</TableCell>
                  <TableCell><Status value={c.status} />{c.overdue && <> <Status value="overdue" /></>}</TableCell>
                  <TableCell>{fmt(c.due_at)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </CardContent></Card>
    </div>
  );
}
