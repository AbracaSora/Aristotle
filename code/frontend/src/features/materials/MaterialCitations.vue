<script setup lang="ts">
    import { computed } from "vue";
    const props = defineProps<{ labels: string[]; result: Record<string, unknown> }>();
    const passages = computed(() => citedPassages(props.result));
    function citedPassages(r: Record<string, unknown>) {
        if (!Array.isArray(r.citations) || !Array.isArray(r.sources)) return [];
        const sources = new Map(r.sources.map((item) => [item?.id, item?.text]));
        return r.citations.map((id) => sources.get(id)).map((text) => (typeof text === "string" ? text : ""));
    }
</script>
<template>
    <div v-for="(ref, i) in labels" :key="i">
        <details v-if="passages[i]" class="passage">
            <summary>出处 {{ i + 1 }} · {{ ref }} <span class="mat-hint">查看引用原文</span></summary>
            <p class="mat-copy">{{ passages[i] }}</p>
        </details>
        <p v-else>出处 {{ i + 1 }} · {{ ref }}</p>
    </div>
</template>
<style scoped>
    .passage summary {
        display: list-item;
    }
</style>
