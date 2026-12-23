<script setup lang="ts">
    import { onMounted, onBeforeUnmount, ref } from "vue";
    import { NSpin } from "naive-ui";

    const props = defineProps<{ since: number }>();
    const seconds = ref(0);
    let timer: number;
    function tick() {
        seconds.value = Math.max(0, Math.floor((Date.now() - props.since) / 1000));
    }
    onMounted(() => {
        tick();
        timer = window.setInterval(tick, 1000);
    });
    onBeforeUnmount(() => window.clearInterval(timer));
</script>
<template>
    <p role="status">
        <NSpin :size="14" /> 正在思考… <span aria-hidden="true">{{ seconds }} 秒</span>
        <small v-if="seconds >= 15">生成时间较长，请勿重复提交。</small
        ><small v-else-if="seconds >= 5">仍在生成，可以停止等待。</small>
    </p>
</template>
