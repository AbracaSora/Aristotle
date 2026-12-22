<script setup lang="ts">
    import { NTab, NTabs, type TabsInst } from "naive-ui";
    import { onMounted, onUnmounted, ref, type Component } from "vue";
    const props = defineProps<{
        tabs: readonly { title: string; icon: Component }[];
        active: number;
        label: string;
        prefix: string;
        vertical?: boolean;
        compact?: boolean;
        panel?: string;
    }>();
    const emit = defineEmits<{ select: [index: number] }>();
    const control = ref<TabsInst>();
    function realign() {
        control.value?.syncBarPosition();
    }
    onMounted(() => window.addEventListener("resize", realign));
    onUnmounted(() => window.removeEventListener("resize", realign));
    function move(event: KeyboardEvent) {
        const last = props.tabs.length - 1;
        const directions: Record<string, number> = {
            Home: 0,
            End: last,
            [props.vertical ? "ArrowDown" : "ArrowRight"]: (props.active + 1) % (last + 1),
            [props.vertical ? "ArrowUp" : "ArrowLeft"]: (props.active + last) % (last + 1),
        };
        const index = directions[event.key];
        if (typeof index !== "number") return;
        event.preventDefault();
        document.getElementById(props.prefix + "-tab-" + index)?.focus();
        emit("select", index);
    }
</script>
<template>
    <NTabs
        ref="control"
        :key="vertical ? 'left' : 'top'"
        class="workspace-tabs"
        :class="{ vertical }"
        :value="active"
        :placement="vertical ? 'left' : 'top'"
        type="line"
        :tabs-padding="0"
        :tab-style="{ padding: 0 }"
        :theme-overrides="{ tabGapMediumLine: '0px', tabGapMediumLineVertical: '0px' }"
        role="tablist"
        :aria-label="label"
        :aria-orientation="vertical ? 'vertical' : 'horizontal'"
        @keydown="move"
    >
        <NTab v-for="(tab, index) in tabs" :name="index" :key="tab.title">
            <button
                type="button"
                :id="prefix + '-tab-' + index"
                role="tab"
                :aria-selected="index === active"
                :aria-controls="panel ?? prefix + '-panel-' + index"
                :tabindex="index === active ? 0 : -1"
                :aria-label="tab.title"
                :title="compact ? tab.title : undefined"
                @click="emit('select', index)"
            >
                <component :is="tab.icon" :size="vertical ? 20 : 18" aria-hidden="true" /><span>{{ tab.title }}</span>
            </button>
        </NTab>
    </NTabs>
</template>
<style scoped>
    .workspace-tabs {
        min-width: 0;
    }
    .workspace-tabs button {
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 8px;
        min-height: 48px;
        background: none;
        border: none;
        padding: 0 16px;
        color: var(--quiet);
        font-size: 16px;
        font-weight: 600;
    }
    button svg {
        flex: none;
    }
    button:focus-visible {
        outline-offset: -3px;
    }
    .workspace-tabs button:is(:hover, [aria-selected="true"]) {
        color: var(--pine);
    }
    .vertical :deep(.n-tabs-nav),
    .vertical :deep(.n-tabs-tab),
    .vertical :deep(.n-tabs-tab__label),
    .vertical :deep(.n-tabs-nav-scroll-content) {
        width: 100%;
    }
    .vertical :deep(.n-tabs-nav-scroll-content) {
        overflow: hidden;
    }
    .vertical :deep(.n-tabs-tab-wrapper) {
        margin: 3px 0;
    }
    .vertical :deep(.n-tabs-tab) {
        overflow: hidden;
        border-radius: 10px;
    }
    .vertical :deep(.n-tabs-tab:hover) {
        background: #f4f7f4;
    }
    .vertical :deep(.n-tabs-tab--active) {
        background: var(--mist);
    }
    .vertical :deep(.n-tabs-bar) {
        left: 0;
        right: auto;
        width: 3px;
    }
    .vertical :deep(.n-tabs-nav-scroll-content)::after {
        display: none;
    }
    .vertical button {
        width: 100%;
        min-width: 0;
        overflow: hidden;
        justify-content: flex-start;
        gap: 14px;
        padding: 0 14px;
        font-weight: 500;
    }
    .vertical button[aria-selected="true"] {
        font-weight: 650;
    }
    @media (max-width: 700px) {
        .workspace-tabs button {
            padding: 0 8px;
            gap: 5px;
            font-size: 15px;
        }
    }
    @media (max-width: 420px) {
        .workspace-tabs button svg {
            display: none;
        }
    }
    @media (prefers-reduced-motion: reduce) {
        .workspace-tabs :deep(*) {
            transition: none !important;
        }
    }
</style>
