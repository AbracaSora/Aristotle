import { computed, inject, onScopeDispose, shallowRef, watch, type InjectionKey, type Ref, type ShallowRef } from "vue";
import type { CourseCall } from "../features/map/course";
import { isConflict } from "../api";

interface Target {
    kind: "task" | "practice";
    id: string;
    key: string;
}

export interface HintControl {
    round: string;
    key: string;
    text: string;
    loading: boolean;
    error: string;
    disabled: boolean;
    request: () => Promise<void>;
}

export const platformHint: InjectionKey<ShallowRef<HintControl | undefined>> = Symbol("platformHint");
export const createHintSlot = () => shallowRef<HintControl>();

type ConflictHandler = (message: string) => Promise<void>;
function sameTarget(item: Target, target?: Target) {
    return item.kind === target?.kind && item.id === target.id && item.key === target.key;
}
function useHintRequest(
    call: CourseCall,
    current: Readonly<Ref<Target | undefined>>,
    busy: Ref<boolean>,
    onConflict: ConflictHandler,
) {
    const text = shallowRef("");
    const error = shallowRef("");
    const loading = shallowRef(false);
    watch(
        current,
        () => {
            text.value = "";
            error.value = "";
        },
        { flush: "sync" },
    );

    async function request() {
        const item = current.value;
        if (!item || busy.value || text.value) return;
        busy.value = loading.value = true;
        error.value = "";
        try {
            const base = item.kind === "task" ? "tasks" : "ai-practices";
            const path = `/${base}/${encodeURIComponent(item.id)}/hints/${encodeURIComponent(item.key)}`;
            const result = await call<{ question_key: string; hint: string }>(path, "POST");
            if (result.question_key !== item.key || !result.hint?.trim()) throw new Error("未收到本题提示，请重试。");
            if (item === current.value) text.value = result.hint;
        } catch (cause) {
            if (item !== current.value) return;
            if (isConflict(cause)) await onConflict(cause.message);
            if (sameTarget(item, current.value))
                error.value = cause instanceof Error ? cause.message : "获取提示失败，请重试。";
        } finally {
            busy.value = loading.value = false;
        }
    }
    return { text, loading, error, request };
}

export function usePlatformHint(
    call: CourseCall,
    target: () => Target | undefined,
    busy: Ref<boolean>,
    onConflict: ConflictHandler,
) {
    const slot = inject(platformHint, null);
    const current = computed<Target | undefined>((previous) => {
        const item = target();
        if (!item || !previous) return item;
        return sameTarget(item, previous) ? previous : item;
    });
    const { text, loading, error, request } = useHintRequest(call, current, busy, onConflict);
    const control = computed(() => {
        const item = current.value;
        if (!item) return;
        return {
            round: item.kind + ":" + item.id,
            key: item.key,
            text: text.value,
            disabled: busy.value,
            loading: loading.value,
            error: error.value,
            request,
        };
    });
    if (slot) {
        watch(
            control,
            (value, previous) => {
                if (value || slot.value === previous) slot.value = value;
            },
            { immediate: true },
        );
        onScopeDispose(() => {
            if (slot.value === control.value) slot.value = undefined;
        });
    }
    return control;
}
