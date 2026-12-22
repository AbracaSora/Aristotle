<script setup lang="ts">
    import type { Component } from "vue";
    defineProps<{ items: readonly { label: string; icon: Component }[]; disabled: boolean }>();
    defineEmits<{ select: [index: number] }>();
</script>
<template>
    <div class="shortcuts" role="group" aria-label="快捷提问">
        <button
            v-for="(item, index) in items"
            :key="item.label"
            type="button"
            :disabled="disabled"
            @click="$emit('select', index)"
        >
            <component :is="item.icon" :size="16" aria-hidden="true" />
            {{ item.label }}
        </button>
    </div>
</template>
<style scoped>
    .shortcuts {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        width: fit-content;
        max-width: 100%;
        gap: 8px;
        margin-top: 12px;
    }
    .shortcuts button {
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 6px;
        border: 1px solid #d9e4db;
        background: white;
        color: #285a49;
        padding: 5px 12px;
        min-height: 34px;
        border-radius: 18px;
        cursor: pointer;
        font-size: 14px;
    }
    .shortcuts button:hover:enabled {
        background: #edf6ef;
        border-color: #7ca997;
    }
    .shortcuts button:disabled {
        opacity: 0.6;
        cursor: wait;
    }
    @media (max-width: 359px) {
        .shortcuts button {
            font-size: 13px;
            gap: 3px;
        }
    }
</style>
