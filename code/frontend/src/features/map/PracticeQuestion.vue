<script setup lang="ts">
    import { Check, X } from "lucide-vue-next";
    import { NProgress } from "naive-ui";
    import type { CourseFeedback, CourseQuestion } from "./course";

    const props = defineProps<{
        question: CourseQuestion;
        number: number;
        answered: number;
        total: number;
        disabled: boolean;
        preset?: boolean;
        feedback?: CourseFeedback;
    }>();
    const selected = defineModel<string>();

    function optionState(id: string) {
        if (!props.feedback) return selected.value === id ? "chosen" : "";
        if (props.feedback.answer.option_id === id) return "right";
        return props.feedback.selected_option_id === id ? "wrong" : "";
    }
</script>
<template>
    <div class="round-line in-question">
        <NProgress
            type="line"
            :show-indicator="false"
            :height="4"
            color="#228464"
            rail-color="#dfe8e1"
            :percentage="Math.round((100 * answered) / total)"
            :aria-label="preset ? '本轮进度' : '小测进度'"
            :aria-valuetext="`已答 ${answered} / ${total} 题`"
        />
        <span>{{ preset ? "本轮已答" : "已答" }} {{ answered }} / {{ total }} 题</span>
    </div>
    <fieldset :disabled="disabled || !!feedback">
        <legend>
            <small>第 {{ number }} 题 <b>单项选择</b></small
            ><span>{{ question.stem }}</span>
        </legend>
        <label v-for="o in question.options" :key="o.id" class="option-row" :class="optionState(o.id)">
            <input v-model="selected" type="radio" :name="preset ? 'preset-option' : question.key" :value="o.id" />
            <span class="option-id">{{ o.id }}</span><span class="option-text">{{ o.text }}</span>
            <span v-if="feedback?.answer.option_id === o.id" class="mark"><Check :size="17" />正确答案</span>
            <span v-else-if="feedback && selected === o.id" class="mark"><X :size="17" />你的选择</span>
        </label>
    </fieldset>
</template>
