<script setup lang="ts">
import { NAlert, NButton } from "naive-ui";
import QuestionAssistant from "../../components/QuestionAssistant.vue";
import type { CourseCall } from "./course";
import { usePersonalAiPractice } from "./usePersonalAiPractice";
const props = defineProps<{knowledgeId: string; unlocked: boolean; assistantActive: boolean; call: CourseCall}>();
const { paper, history, question, feedback, selected, pending, createId, busy, error, active, offset, total,
  unanswered, create, submit, next, open, refresh, more, abandon } = usePersonalAiPractice(props);
const status = {generating:"生成中", ready:"待完成", completed:"已完成", generation_failed:"生成失败", abandoned:"已结束"};
</script>
<template>
  <section class="personal-practice" aria-label="个人 AI 加练">
    <h4>个人 AI 加练</h4>
    <p>可随时练习本知识点，每次 3 题，逐题查看反馈。加练单独保存，不改变课程进度、掌握状态或先修解锁。</p>
    <NAlert v-if="error" type="warning">{{error}}</NAlert>
    <NButton :disabled="busy || !unlocked" @click="refresh">刷新加练</NButton>
    <p v-if="!unlocked">完成先修要求后即可加练。</p>
    <NButton v-else-if="!active" :loading="busy" @click="create">{{createId ? '重试生成加练' : '生成个人加练（3 题）'}}</NButton>
    <NButton v-else-if="active.practice_id !== paper?.practice_id" :disabled="busy" @click="open(active.practice_id)">继续未完成加练</NButton>
    <template v-if="paper">
      <p v-if="paper.status === 'generating'" role="status">正在生成个人加练…</p>
      <NAlert v-if="paper.error" type="warning">{{paper.error.message}}</NAlert>
      <p v-if="paper.status === 'completed'" role="status">本轮加练已完成 · 答对 {{paper.correct}} / {{paper.question_count}} 题</p>
      <p v-else-if="paper.status === 'abandoned'">本轮加练已结束，已提交答案保留。</p>
      <p v-if="paper.questions.length">本轮加练已答 {{paper.answered}} / {{paper.question_count}} 题</p>
      <QuestionAssistant v-if="assistantActive && question" :key="paper.practice_id + question.key + !!feedback"
        :knowledge-id="knowledgeId" :stem="question.stem" :options="question.options.map(o=>o.text)" :call="call"
        :correct="feedback?.correct" :explanation="feedback?.explanation" />
      <form v-if="paper.status === 'ready' && question && !feedback" @submit.prevent="submit">
        <fieldset :disabled="busy || !!pending"><legend>{{question.stem}}</legend>
          <label v-for="option in question.options" :key="option.id"><input v-model="selected" type="radio"
            :name="'personal-' + question.key" :value="option.id"> {{option.text}}</label>
        </fieldset>
        <NButton attr-type="submit" :loading="busy" :disabled="!selected">{{pending ? '重试提交本题' : '提交加练本题'}}</NButton>
      </form>
      <div v-if="feedback" class="feedback" role="status">
        {{feedback.correct ? '加练答对了' : '加练答错了'}} · 正确选项 {{feedback.answer.option_id}}。{{feedback.explanation}}
        <NButton v-if="paper.status === 'ready' && unanswered.length" :disabled="busy" @click="next">下一道加练题</NButton>
      </div>
      <NButton v-if="['ready','generating'].includes(paper.status)" :disabled="busy || !!pending" @click="abandon">结束本轮加练</NButton>
      <details v-for="(item, index) in paper.feedback" :key="item.question_key">
        <summary>已答第 {{index + 1}} 题 · {{item.correct ? '正确' : '错误'}}</summary>
        <p>{{paper.questions.find(q=>q.key===item.question_key)?.stem}}</p>
        <p>正确选项 {{item.answer.option_id}}。{{item.explanation}}</p>
      </details>
    </template>
    <nav v-if="history.length" aria-label="个人加练历史">
      <h5>个人加练历史</h5>
      <NButton v-for="row in history" :key="row.practice_id" :disabled="busy"
        :aria-current="paper?.practice_id === row.practice_id ? 'true' : undefined" @click="open(row.practice_id)">
        {{new Date(row.created_at).toLocaleString('zh-CN')}} · {{status[row.status]}} · {{row.answered}} / {{row.question_count}} 题
      </NButton>
      <NButton v-if="offset < total" :disabled="busy" @click="more">加载更早加练</NButton>
    </nav>
  </section>
</template>
<style scoped>
.personal-practice{margin-top:24px;padding-top:18px;border-top:1px solid #dce5df}fieldset{border:0;padding:0;margin:12px 0}
label{display:block;padding:6px 0}button{margin:5px 8px 5px 0}.feedback{padding:12px;background:#edf4eb}nav{margin-top:18px}details{margin:10px 0}
</style>
