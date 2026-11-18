import { Inbox } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import {
  EndpointCode,
  EndpointNote,
  PendingAction,
  PlatformTable,
  type PlatformColumn,
} from "@/pages/platform/platform-ui";

type NotificationRow = {
  at: string;
  title: string;
  kind: string;
  read: string;
};

const COLUMNS: PlatformColumn<NotificationRow>[] = [
  { key: "at", header: "Waktu", numeric: true, cell: (row) => row.at },
  { key: "title", header: "Notifikasi", cell: (row) => row.title },
  { key: "kind", header: "Jenis", cell: (row) => row.kind },
  { key: "read", header: "Dibaca", cell: (row) => row.read },
];

/** B4 notification page. UI-only: no notification endpoint exists yet, so the list stays honestly empty. */
export default function NotificationsPage() {
  return (
    <div>
      <PageHeader
        title="Notifikasi"
        description="Pemberitahuan persetujuan, penolakan, dan job pemindaian."
        actions={
          <PendingAction
            icon={Inbox}
            label="Tandai semua dibaca"
            reason="Menunggu endpoint PATCH /notifications/{id}/read di backend"
          />
        }
      />

      <PlatformTable
        columns={COLUMNS}
        state={{
          kind: "pending",
          title: "Belum ada notifikasi",
          description:
            "Endpoint notifikasi belum ada di backend, jadi tidak ada pemberitahuan yang bisa ditampilkan. Tidak ada penghitung belum dibaca yang dibuat-buat.",
        }}
      />

      <EndpointNote>
        Menunggu API backend: <EndpointCode>GET /notifications</EndpointCode>,{" "}
        <EndpointCode>PATCH /notifications/&#123;id&#125;/read</EndpointCode>.
      </EndpointNote>
    </div>
  );
}
