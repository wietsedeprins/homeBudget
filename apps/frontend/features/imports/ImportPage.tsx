"use client";

import { useState } from "react";

import { ImportHistory } from "./ImportHistory";
import { UploadForm } from "./UploadForm";

export function ImportPage() {
  const [refreshKey, setRefreshKey] = useState(0);
  return (
    <div className="stack">
      <UploadForm onImported={() => setRefreshKey((k) => k + 1)} />
      <ImportHistory refreshKey={refreshKey} />
    </div>
  );
}
