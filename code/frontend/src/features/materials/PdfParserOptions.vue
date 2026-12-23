<script setup lang="ts">
    import type { PdfParser } from "./materials";

    defineProps<{ available: boolean; locked: boolean; hasFile: boolean }>();
    const parser = defineModel<PdfParser>("parser", { required: true });
    const allowMineru = defineModel<boolean>("allowMineru", { required: true });
</script>

<template>
    <div class="pdf-parser" role="radiogroup" aria-label="解析方式">
        <strong>解析方式</strong>
        <label><input type="radio" name="parser" v-model="parser" value="local" :disabled="locked" />本地解析</label>
        <label :class="{ unavailable: !available }">
            <input type="radio" name="parser" v-model="parser" value="mineru" :disabled="locked || !available" />
            MinerU 智能解析
            <span v-if="!available" class="mat-hint">（未启用）</span>
        </label>
    </div>
    <span v-if="parser === 'local'" class="mat-hint">适合文字版 PDF。由本服务器提取文字，解析时不外发文件。</span>
    <template v-else>
        <span class="mat-hint">适合公式、表格和复杂排版。文件发出后无法撤回。</span>
        <label class="mat-check">
            <input v-model="allowMineru" type="checkbox" :disabled="locked || !hasFile" />
            同意将本次整份 PDF 发送至 MinerU 进行解析
        </label>
    </template>
</template>

<style scoped>
    .pdf-parser,
    .pdf-parser label {
        display: flex;
        align-items: center;
        gap: 8px;
    }
    .pdf-parser {
        flex-wrap: wrap;
        column-gap: 20px;
        margin-top: 8px;
    }
    .pdf-parser label {
        cursor: pointer;
    }
    .pdf-parser .unavailable {
        color: var(--quiet);
        cursor: not-allowed;
    }
    .pdf-parser input {
        margin: 0;
        width: 16px;
        height: 16px;
        accent-color: var(--pine);
    }
</style>
