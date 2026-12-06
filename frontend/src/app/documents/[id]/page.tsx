import { Suspense } from "react";

import { DocumentInspector } from "../../../components/DocumentInspector";

export default function DocumentPage() {
  return (
    <Suspense fallback={<p className="text-ink-faint">Loading document…</p>}>
      <DocumentInspector />
    </Suspense>
  );
}
