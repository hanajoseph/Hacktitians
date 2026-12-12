import { Activity } from "lucide-react";
import { EmptyState, PageHeader } from "../components/Feedback";

export default function IncidentRadar() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="Incident Radar (MailPilot Pulse)"
        subtitle="Detect recurring cross-customer complaints and emerging incidents from real ticket patterns."
      />
      <EmptyState
        icon={Activity}
        title="MailPilot Pulse arrives in Phase 12 (MP2-10)"
        description="Cross-customer clustering, affected customer counts, evidence summaries, and Suspected / Confirmed / Resolved incident workflows will connect here without merging individual customer tickets."
      />
    </div>
  );
}
