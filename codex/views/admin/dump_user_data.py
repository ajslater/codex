"""Admin endpoint: snapshot the user-data sidecar from the main DB."""

from drf_spectacular.utils import extend_schema
from rest_framework.response import Response

from codex.serializers.admin.user_data import UserDataExportSerializer
from codex.user_data.dump import snapshot_sidecar
from codex.views.admin.auth import AdminAPIView


class AdminDumpUserDataView(AdminAPIView):
    """Write a fresh dated, compressed user-data sidecar backup."""

    @extend_schema(request=None, responses=UserDataExportSerializer)
    def post(self, *_args, **_kwargs) -> Response:
        """Run the snapshot synchronously and return per-table counts."""
        counts = snapshot_sidecar()
        total = sum(counts.values())
        return Response({"written": counts, "total": total})
