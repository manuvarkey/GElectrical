// SPDX-License-Identifier: MIT
import { nextTick, onMounted, shallowRef, watch, type Ref } from "vue";
import { useTheme } from "../theme/useTheme";
import { FALLBACK_CHART_THEME, readChartTheme } from "./theme";
import type { EuiChartTheme } from "./types";

/** Chart colours and font of `element`, re-read when the EngineeringUI theme changes. */
export function useChartTheme(element: Ref<HTMLElement | null | undefined>): Ref<EuiChartTheme> {
  const theme = shallowRef<EuiChartTheme>(FALLBACK_CHART_THEME);
  const { resolved, fontsVersion } = useTheme();
  const update = () => {
    theme.value = readChartTheme(element.value);
  };
  onMounted(update);
  watch([resolved, fontsVersion], () => nextTick(update));
  return theme;
}
