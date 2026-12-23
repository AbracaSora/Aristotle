<script setup lang="ts">
    import { NButton, NPopconfirm, NTooltip } from "naive-ui";
    import { Eraser } from "lucide-vue-next";
    defineEmits<{ clear: [] }>();
</script>
<template>
    <NPopconfirm placement="bottom-end" positive-text="确认清空" negative-text="取消" @positive-click="$emit('clear')">
        <template #trigger>
            <NTooltip>
                <template #trigger>
                    <NButton class="clear-chat" quaternary circle aria-label="清空对话">
                        <Eraser :size="17" />
                    </NButton>
                </template>
                清空当前对话和草稿
            </NTooltip>
        </template>
        清空当前对话和草稿？清空后无法恢复。
    </NPopconfirm>
</template>
