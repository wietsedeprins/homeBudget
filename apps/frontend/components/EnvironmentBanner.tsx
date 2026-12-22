"use client";

import { useEffect, useState } from "react";

import { fetchEnvironment } from "@/lib/api";

/**
 * Duidelijke banner in een testomgeving, zodat fictieve demogegevens nooit voor echte
 * KBC-gegevens worden aangezien (en omgekeerd).
 */
const DEFAULT_LOAD = () => fetchEnvironment();

export function EnvironmentBanner({
  load = DEFAULT_LOAD,
}: {
  load?: () => Promise<string | null>;
}) {
  const [environment, setEnvironment] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
    load().then((env) => {
      if (active) setEnvironment(env);
    });
    return () => {
      active = false;
    };
  }, [load]);

  if (environment !== "test") return null;
  return (
    <div className="environment-banner" role="status">
      <strong>Testomgeving</strong> – fictieve demogegevens, geen echte KBC-gegevens. Wijzigingen
      hier hebben geen invloed op productie.
    </div>
  );
}
