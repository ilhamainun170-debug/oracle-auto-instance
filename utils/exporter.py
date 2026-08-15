"""
Data Exporter Utility Module.
Exports instance history records into CSV, JSON, and PDF reports.
"""

import csv
import json
from pathlib import Path
from typing import List, Optional
from db.models import InstanceHistoryRecord
from logger.log_manager import logger

try:
    from reportlab.lib.pagesizes import letter
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors
    HAS_REPORTLAB = True
except ImportError:
    HAS_REPORTLAB = False


class HistoryExporter:
    """Exports instance history records to CSV, JSON, or PDF formats."""

    @staticmethod
    def export_to_csv(records: List[InstanceHistoryRecord], output_path: str = "./instance_history.csv") -> str:
        """Exports history records to a CSV file."""
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        headers = [
            "ID", "Session ID", "Instance Name", "OCID", "Status", "Shape", "OCPUs", "RAM (GB)",
            "Boot Vol (GB)", "Public IPv4", "Region", "AD", "FD", "Attempts", "Duration (s)", "Created At"
        ]
        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(headers)
            for r in records:
                writer.writerow([
                    r.id, r.session_id, r.instance_name, r.instance_ocid or "", r.status, r.shape,
                    r.ocpus, r.memory_gb, r.boot_volume_gb, r.public_ip or "", r.region,
                    r.availability_domain, r.fault_domain, r.attempt_count, r.duration_seconds or 0, r.created_at or ""
                ])
        logger.info(f"History successfully exported to CSV: {output_path}")
        return output_path

    @staticmethod
    def export_to_json(records: List[InstanceHistoryRecord], output_path: str = "./instance_history.json") -> str:
        """Exports history records to a JSON file."""
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        data = [r.model_dump() for r in records]
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, default=str)
        logger.info(f"History successfully exported to JSON: {output_path}")
        return output_path

    @staticmethod
    def export_to_pdf(records: List[InstanceHistoryRecord], output_path: str = "./instance_history.pdf") -> str:
        """Exports history records to a PDF report."""
        if not HAS_REPORTLAB:
            raise ImportError("ReportLab library is required for PDF export.")

        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        doc = SimpleDocTemplate(output_path, pagesize=letter)
        styles = getSampleStyleSheet()
        elements = []

        title_style = ParagraphStyle(
            'TitleStyle',
            parent=styles['Heading1'],
            fontSize=18,
            leading=22,
            textColor=colors.HexColor("#003B46")
        )
        elements.append(Paragraph("Oracle Cloud Auto Instance Creator — Audit Report", title_style))
        elements.append(Spacer(1, 12))

        table_data = [["Instance Name", "Status", "Shape", "Public IP", "Region / AD", "Retries", "Created At"]]
        for r in records:
            table_data.append([
                r.instance_name,
                r.status,
                r.shape,
                r.public_ip or "N/A",
                f"{r.region}\n{r.availability_domain}",
                str(r.attempt_count),
                str(r.created_at)[:19] if r.created_at else "N/A"
            ])

        t = Table(table_data, colWidths=[110, 60, 100, 90, 80, 50, 90])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#07575B")),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 9),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 6),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor("#F4F6F7")),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('FONTSIZE', (0, 1), (-1, -1), 8),
        ]))
        elements.append(t)

        doc.build(elements)
        logger.info(f"History successfully exported to PDF: {output_path}")
        return output_path
