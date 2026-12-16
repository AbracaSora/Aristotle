<script setup lang="ts">
    import { ref } from "vue";
    import { NButton, NCollapseTransition } from "naive-ui";
    import { ChevronDown, ChevronRight } from "lucide-vue-next";

    defineProps<{ title: string }>();
    const expanded = ref(false);
</script>

<template>
    <div class="review-disclosure">
        <NButton text :aria-expanded="expanded" @click="expanded = !expanded">
            <template #icon><component :is="expanded ? ChevronDown : ChevronRight" /></template>
            {{ title }}
        </NButton>
        <NCollapseTransition :show="expanded">
            <slot />
        </NCollapseTransition>
    </div>
</template>

<style scoped>
    .review-disclosure {
        text-align: left;
        margin-top: 10px;
        overflow-wrap: anywhere;
    }
    .review-disclosure .n-button {
        max-width: 100%;
        min-height: 34px;
        text-align: left;
        white-space: normal;
        line-height: 1.55;
    }
    .review-disclosure :deep(.n-button__content) {
        min-width: 0;
        white-space: normal;
    }
</style>
