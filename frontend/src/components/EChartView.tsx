"use client";

import { useEffect, useMemo, useRef } from "react";
import * as echarts from "echarts";

import {
  type ResolvedTheme,
  type ThemeName,
  useAppPreferences,
} from "@/lib/theme";

interface EChartViewProps {
  option: Record<string, unknown>;
  height?: number;
  caption?: string;
  enableZoom?: boolean;
  onPointClick?: (categoryName: string) => void;
  onChartReady?: (chart: echarts.ECharts | null) => void;
}

interface ChartPalette {
  series: string[];
  textPrimary: string;
  textSecondary: string;
  axisLine: string;
  splitLine: string;
  tooltipBg: string;
  tooltipBorder: string;
  zoomFill: string;
}

/** Chart colours aligned to each selectable theme and its light/dark mode. */
const CHART_PALETTES: Record<ThemeName, Record<ResolvedTheme, ChartPalette>> = {
  "royal-silver": {
    light: {
      series: ["#17233D", "#34528A", "#5B82C4", "#747D8B", "#475569"],
      textPrimary: "#17233D",
      textSecondary: "#252C38",
      axisLine: "#D9DDE4",
      splitLine: "#E8EBF0",
      tooltipBg: "#FFFFFF",
      tooltipBorder: "#D9DDE4",
      zoomFill: "rgba(52, 82, 138, 0.14)",
    },
    dark: {
      series: ["#7895C8", "#A3B8DE", "#7FA99B", "#C5A875", "#96A0B2"],
      textPrimary: "#F1F3F6",
      textSecondary: "#AAB2BE",
      axisLine: "#343B46",
      splitLine: "#252B35",
      tooltipBg: "#222730",
      tooltipBorder: "#343B46",
      zoomFill: "rgba(120, 149, 200, 0.20)",
    },
  },
  "midnight-azure": {
    light: {
      series: ["#10304F", "#1F5F9E", "#3D82C4", "#5E7FA6", "#2F587F"],
      textPrimary: "#14243B",
      textSecondary: "#364A64",
      axisLine: "#CFDAE9",
      splitLine: "#E0E8F3",
      tooltipBg: "#FFFFFF",
      tooltipBorder: "#CFDAE9",
      zoomFill: "rgba(31, 95, 158, 0.16)",
    },
    dark: {
      series: ["#6FB3F2", "#9CCBF7", "#4C8BC9", "#7FA8D4", "#B4D4F5"],
      textPrimary: "#EEF4FB",
      textSecondary: "#B4C5D9",
      axisLine: "#2B435F",
      splitLine: "#1B3049",
      tooltipBg: "#1B3049",
      tooltipBorder: "#2B435F",
      zoomFill: "rgba(111, 179, 242, 0.22)",
    },
  },
  "forest-sage": {
    light: {
      series: ["#203C2E", "#2F6B4F", "#5B9174", "#7E8F72", "#3F5D4B"],
      textPrimary: "#1E2A22",
      textSecondary: "#405345",
      axisLine: "#D8DDD2",
      splitLine: "#ECEFE6",
      tooltipBg: "#FFFFFF",
      tooltipBorder: "#D8DDD2",
      zoomFill: "rgba(47, 107, 79, 0.16)",
    },
    dark: {
      series: ["#7FC29A", "#A8D6B9", "#5DA37C", "#B9C7A8", "#8FA697"],
      textPrimary: "#EEF5F0",
      textSecondary: "#B6C8BC",
      axisLine: "#2F4238",
      splitLine: "#1F2E26",
      tooltipBg: "#1F2E26",
      tooltipBorder: "#2F4238",
      zoomFill: "rgba(127, 194, 154, 0.22)",
    },
  },
  "warm-sandstone": {
    light: {
      series: ["#3A2E24", "#8A5A2B", "#B0804F", "#9A8A76", "#6A5846"],
      textPrimary: "#2E2620",
      textSecondary: "#51453B",
      axisLine: "#E0D5C0",
      splitLine: "#F0E8D9",
      tooltipBg: "#FFFDF8",
      tooltipBorder: "#E0D5C0",
      zoomFill: "rgba(138, 90, 43, 0.16)",
    },
    dark: {
      series: ["#D2A36A", "#E4C191", "#B08455", "#CAB79E", "#A89681"],
      textPrimary: "#F5EFE5",
      textSecondary: "#CDBFAD",
      axisLine: "#423A30",
      splitLine: "#2D2720",
      tooltipBg: "#2D2720",
      tooltipBorder: "#423A30",
      zoomFill: "rgba(210, 163, 106, 0.22)",
    },
  },
};

function buildThemedOption(
  raw: Record<string, unknown>,
  theme: ResolvedTheme,
  themeName: ThemeName,
  enableZoom: boolean,
): Record<string, unknown> {
  const tokens = CHART_PALETTES[themeName][theme];
  const palette = tokens.series;
  const textPrimary = tokens.textPrimary;
  const textSecondary = tokens.textSecondary;
  const axisLine = tokens.axisLine;
  const splitLine = tokens.splitLine;
  const tooltipBg = tokens.tooltipBg;
  const tooltipBorder = tokens.tooltipBorder;

  const baseTitle =
    (raw.title as Record<string, unknown> | undefined) ?? undefined;
  const baseLegend =
    (raw.legend as Record<string, unknown> | undefined) ?? undefined;
  const baseTooltip =
    (raw.tooltip as Record<string, unknown> | undefined) ?? undefined;
  const baseX = (raw.xAxis as Record<string, unknown> | undefined) ?? undefined;
  const baseY = (raw.yAxis as Record<string, unknown> | undefined) ?? undefined;
  const baseSeries = Array.isArray(raw.series)
    ? (raw.series as Array<Record<string, unknown>>)
    : [];
  const isPie = baseSeries.some((s) => s.type === "pie");

  return {
    ...raw,
    backgroundColor: "transparent",
    color: palette,
    ...(baseTitle
      ? {
          title: {
            ...baseTitle,
            textStyle: {
              ...(baseTitle.textStyle as Record<string, unknown> | undefined),
              color: textPrimary,
              fontSize: 14,
              fontWeight: 600,
            },
          },
        }
      : {}),
    ...(baseLegend
      ? {
          legend: {
            ...baseLegend,
            textStyle: {
              ...(baseLegend.textStyle as Record<string, unknown> | undefined),
              color: textSecondary,
            },
          },
        }
      : {}),
    tooltip: {
      ...(baseTooltip ?? {}),
      backgroundColor: tooltipBg,
      borderColor: tooltipBorder,
      borderWidth: 1,
      textStyle: { color: textPrimary, fontSize: 12 },
    },
    ...(baseX
      ? {
          xAxis: {
            ...baseX,
            nameTextStyle: { color: textSecondary, fontSize: 11 },
            axisLabel: {
              ...(baseX.axisLabel as Record<string, unknown> | undefined),
              color: textSecondary,
            },
            axisLine: { lineStyle: { color: axisLine } },
          },
        }
      : {}),
    ...(baseY
      ? {
          yAxis: {
            ...baseY,
            nameTextStyle: { color: textSecondary, fontSize: 11 },
            axisLabel: {
              ...(baseY.axisLabel as Record<string, unknown> | undefined),
              color: textSecondary,
            },
            splitLine: { lineStyle: { color: splitLine } },
          },
        }
      : {}),
    ...(enableZoom && !isPie && baseX
      ? {
          dataZoom: [
            { type: "inside", xAxisIndex: 0 },
            {
              type: "slider",
              xAxisIndex: 0,
              height: 18,
              bottom: 6,
              borderColor: axisLine,
              fillerColor: tokens.zoomFill,
              handleStyle: { color: palette[0] },
              textStyle: { color: textSecondary, fontSize: 10 },
            },
          ],
        }
      : {}),
    series: baseSeries.map((s, idx) => ({
      ...s,
      itemStyle: {
        ...(s.itemStyle as Record<string, unknown> | undefined),
        color: palette[idx % palette.length],
        borderRadius: s.type === "bar" ? [6, 6, 0, 0] : undefined,
      },
      emphasis: {
        focus: "series",
      },
    })),
  };
}

export function EChartView({
  option,
  height = 340,
  caption,
  enableZoom = false,
  onPointClick,
  onChartReady,
}: EChartViewProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const { resolvedTheme, themeName } = useAppPreferences();

  const themedOption = useMemo(
    () => buildThemedOption(option, resolvedTheme, themeName, enableZoom),
    [option, resolvedTheme, themeName, enableZoom],
  );

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const chart = echarts.init(el);
    chart.setOption(themedOption, true);
    onChartReady?.(chart);

    if (onPointClick) {
      chart.on("click", (params) => {
        const label =
          typeof params.name === "string" && params.name.trim()
            ? params.name
            : "";
        if (label) onPointClick(label);
      });
    }

    const observer = new ResizeObserver(() => {
      chart.resize();
    });
    observer.observe(el);

    return () => {
      onChartReady?.(null);
      observer.disconnect();
      chart.dispose();
    };
  }, [themedOption, onPointClick, onChartReady]);

  return (
    <div className="space-y-2">
      <div
        ref={containerRef}
        style={{ height: `${height}px` }}
        className="w-full rounded-xl bg-canvas/50 p-2"
        role="img"
        aria-label={caption ?? "Theme-aware interactive data visualization"}
      />
      {caption && (
        <p className="text-xs leading-relaxed text-ink-muted">{caption}</p>
      )}
    </div>
  );
}
