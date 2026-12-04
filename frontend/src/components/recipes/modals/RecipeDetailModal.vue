<script setup>
import { ref, computed } from 'vue'
import Dialog from 'primevue/dialog'
import Button from 'primevue/button'

const recipe = defineModel('recipe', { default: null })
const emit = defineEmits(['verified'])

const isConfirming = ref(false)

// Сбор строк таблицы закладки сырья с учетом флага is_intermediate
const rows = computed(() => {
    if (!recipe.value?.variants?.length) return []
    const variants = recipe.value.variants

    const allRows = []
    const seen = new Set()

    for (const v of variants) {
        for (const ing of (v.ingredients || [])) {
            // Используем составной ключ, чтобы одноименный продукт и подытог не склеивались
            const isInter = Boolean(ing.is_intermediate)
            const key = `${ing.name}__${isInter}`
            if (!seen.has(key)) {
                seen.add(key)
                allRows.push({
                    name: ing.name,
                    order: ing.item_order ?? ing.order ?? 999,
                    is_intermediate: isInter
                })
            }
        }
    }

    allRows.sort((a, b) => a.order - b.order)

    return allRows.map(row => ({
        name: row.name,
        is_intermediate: row.is_intermediate,
        cells: variants.map(v => {
            const item = (v.ingredients || []).find(
                ing => ing.name === row.name && Boolean(ing.is_intermediate) === row.is_intermediate
            )
            return {
                gross: item?.gross_weight ?? '—',
                net: item?.net_weight ?? '—'
            }
        })
    }))
})

// Расчет КБЖУ для каждой колонки (I, II, III)
const nutritionRows = computed(() => {
    const nutList = recipe.value?.nutrition || []
    const variants = recipe.value?.variants || []
    if (!nutList.length || !variants.length) return []

    const fallbackNut = nutList[0]
    const fallbackWeight = Number(fallbackNut.output_weight) || 100

    return variants.map(v => {
        // Ищем точное КБЖУ для текущей колонки или берем базовое для пересчета
        const exactNut = nutList.find(n => n.variant_id === v.id)
        const baseNut = exactNut || fallbackNut
        const baseWeight = Number(baseNut.output_weight) || fallbackWeight

        const targetWeight = Number(v.output_weight) || baseWeight
        const ratio = exactNut ? 1 : targetWeight / baseWeight
        const isExactMatch = Boolean(exactNut) || Math.abs(targetWeight - baseWeight) < 0.01

        const calc = (val, decimals = 2) => {
            if (val === null || val === undefined) return '—'
            return Number((Number(val) * ratio).toFixed(decimals))
        }

        return {
            id: v.id,
            category: v.category,
            output_weight: targetWeight,
            proteins_total: calc(baseNut.proteins_total, 2),
            fats_total: calc(baseNut.fats_total, 2),
            carbs_total: calc(baseNut.carbs_total, 2),
            calories: calc(baseNut.calories, 0),
            isCalculated: !isExactMatch
        }
    })
})

// Подтверждение проверки рецепта на бэкенде
async function confirmRecipe() {
    if (!recipe.value || isConfirming.value) return
    isConfirming.value = true

    try {
        const response = await fetch(`/api/recipes/${recipe.value.id}/verify`, {
            method: 'PATCH',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ is_checked: 1 })
        })

        if (!response.ok) {
            throw new Error(`Ошибка сервера: ${response.status}`)
        }

        recipe.value.is_checked = true
        emit('verified', recipe.value.id)
    } catch (error) {
        console.error('Не удалось подтвердить рецепт:', error)
        alert('Ошибка при сохранении статуса проверки. Попробуйте еще раз.')
    } finally {
        isConfirming.value = false
    }
}

function close() {
    recipe.value = null
}

function printCard() {
    window.print()
}
</script>

<template>
    <Dialog
        v-if="recipe"
        :visible="!!recipe"
        @update:visible="close"
        modal
        :showHeader="false"
        class="w-11/12 max-w-4xl xui-dialog"
        contentClass="!p-0 !bg-[#1c2636] !border !border-[#2b394e] !rounded-xl overflow-hidden shadow-2xl"
    >
        <div
            id="print-area"
            class="bg-[#1c2636] text-[#e2e8f0]"
        >
            <!-- Шапка модального окна -->
            <div
                class="flex flex-wrap items-start justify-between gap-4 border-b border-[#2b394e] px-6 py-4 bg-[#182130] print-header">
                <div>
                    <div class="flex flex-wrap items-center gap-2 mb-1.5">
                        <span
                            class="px-2.5 py-0.5 rounded-full text-xs font-mono font-semibold bg-[#10a37f]/15 text-[#13b890] border border-[#10a37f]/35 print-tag"
                        >
                            ТТК № {{ recipe.ttk_code }}
                        </span>
                        <span
                            v-if="recipe.section"
                            class=" max-w-32 truncate px-2.5 py-0.5 rounded-full text-xs font-medium bg-[#a855f7]/15 text-[#c084fc] border border-[#a855f7]/35 print-tag"
                        >
                            {{ recipe.section }}
                        </span>
                        <span
                            class="px-2.5 py-0.5 rounded-full text-xs font-mono bg-[#222e42] text-[#94a3b8] border border-[#364761] no-print"
                        >
                            Колонок: {{ recipe.variants?.length || 0 }}
                        </span>

                        <!-- Бейдж статуса проверки -->
                        <span
                            v-if="!recipe.is_checked"
                            class="px-2.5 py-0.5 rounded-full text-xs font-medium bg-[#ef4444]/20 text-[#f87171] border border-[#ef4444]/35 flex items-center gap-1.5 no-print"
                        >
                            <i class="pi pi-exclamation-triangle text-[11px]"></i>
                            Не проверено
                        </span>
                        <span
                            v-else
                            class="px-2.5 py-0.5 rounded-full text-xs font-medium bg-[#10a37f]/15 text-[#13b890] border border-[#10a37f]/35 flex items-center gap-1.5 no-print"
                        >
                            <i class="pi pi-check-circle text-[11px]"></i>
                            Проверено
                        </span>
                    </div>
                    <h2 class="text-base sm:text-2xl font-semibold text-white print-title">
                        {{ recipe.title }}
                    </h2>
                </div>

                <div class="h-10 flex items-center gap-3 no-print shrink-0">
                    <Button
                        label="Печать ТТК"
                        icon="pi pi-print"
                        class="h-full xui-btn xui-btn-teal"
                        @click="printCard"
                    />
                    <button
                        type="button"
                        @click="close"
                        class="px-3 h-full rounded-lg bg-[#222e42] hover:bg-[#ef4444]/20 border border-[#364761] hover:border-[#ef4444]/50 text-[#cbd5e1] hover:text-[#f87171] text-xs font-medium flex items-center gap-1.5 cursor-pointer transition-colors"
                    >
                        <i class="pi pi-times text-xs"></i>
                        <span>Закрыть</span>
                    </button>
                </div>
            </div>

            <!-- Предупреждающий баннер для непроверенной ТТК -->
            <div
                v-if="!recipe.is_checked"
                class="bg-[#ef4444]/10 border-b border-[#ef4444]/35 px-6 py-3.5 flex flex-wrap items-center justify-between gap-4 no-print"
            >
                <div class="flex items-center gap-3">
                    <div
                        class="w-8 h-8 rounded-lg bg-[#ef4444]/20 border border-[#ef4444]/35 flex items-center justify-center shrink-0 text-[#f87171]">
                        <i class="pi pi-exclamation-circle text-sm"></i>
                    </div>
                    <div class="text-xs">
                        <p class="font-semibold text-[#f87171]">
                            Данные этой ТТК еще не проверены
                        </p>
                        <p class="text-[#cbd5e1] mt-0.5">
                            Сверьте закладку сырья, технологию и КБЖУ с оригиналом перед использованием в работе.
                        </p>
                    </div>
                </div>

                <Button
                    label="Подтвердить"
                    icon="pi pi-check"
                    :loading="isConfirming"
                    @click="confirmRecipe"
                    class="!bg-[#10a37f] hover:!bg-[#0e906f] !border-[#10a37f] !text-white !text-xs !font-medium !px-3.5 !py-2 shrink-0"
                />
            </div>

            <div class="p-6">
                <!-- Таблица закладки сырья -->
                <div class="overflow-x-auto mb-6 rounded-xl border border-[#2b394e] bg-[#151e29] print-border">
                    <table class="w-full border-collapse text-xs">
                        <thead>
                            <tr class="bg-[#222e42] text-white print-th">
                                <th
                                    rowspan="2"
                                    class="border border-[#2b394e] px-3.5 py-2.5 text-left font-semibold print-border"
                                >
                                    Наименование сырья и продуктов
                                </th>
                                <th
                                    v-for="v in recipe.variants"
                                    :key="v.id"
                                    colspan="2"
                                    class="border border-[#2b394e] px-2 py-2 text-center font-semibold print-border print-text"
                                >
                                    <span
                                        class="px-2.5 py-0.5 rounded-full bg-[#10a37f]/15 text-[#13b890] border border-[#10a37f]/35 print-tag"
                                    >
                                        {{ v.category }} колонка
                                    </span>
                                </th>
                            </tr>
                            <tr class="bg-[#1c2636] text-[#8a99ad] print-th">
                                <template
                                    v-for="v in recipe.variants"
                                    :key="'sub-' + v.id"
                                >
                                    <th
                                        class="border border-[#2b394e] px-2 py-1.5 text-center w-20 font-medium print-border">
                                        Брутто г.
                                    </th>
                                    <th
                                        class="border border-[#2b394e] px-2 py-1.5 text-center w-20 font-medium print-border">
                                        Нетто г.
                                    </th>
                                </template>
                            </tr>
                        </thead>
                        <tbody>
                            <tr
                                v-for="(row, rIdx) in rows"
                                :key="rIdx"
                                :class="row.is_intermediate
                                    ? 'bg-[#192334] font-semibold border-y border-[#364761]'
                                    : 'hover:bg-[#1c2636] transition-colors'"
                            >
                                <td class="border border-[#2b394e] px-3.5 py-2 print-border">
                                    <div class="flex items-center justify-between gap-2">
                                        <span :class="row.is_intermediate ? 'text-[#e2e8f0] pl-2' : 'text-white'">
                                            {{ row.name }}
                                        </span>
                                    </div>
                                </td>
                                <template
                                    v-for="(cell, cIdx) in row.cells"
                                    :key="cIdx"
                                >
                                    <td
                                        class="border border-[#2b394e] px-2 py-2 text-center font-mono print-border print-text"
                                        :class="row.is_intermediate ? 'text-[#64748b]' : 'text-[#94a3b8]'"
                                    >
                                        {{ cell.gross }}
                                    </td>
                                    <td
                                        class="border border-[#2b394e] px-2 py-2 text-center font-mono text-white print-border print-text">
                                        <span
                                            class="px-2 py-0.5 rounded print-tag"
                                            :class="row.is_intermediate
                                                ? 'bg-[#6366f1]/15 text-[#a4b5fc] border border-[#6366f1]/40'
                                                : 'bg-[#222e42] border border-[#364761]/60'"
                                        >
                                            {{ cell.net }}
                                        </span>
                                    </td>
                                </template>
                            </tr>

                            <tr class="bg-[#182130] font-semibold print-th print-text">
                                <td class="border border-[#2b394e] px-3.5 py-2.5 text-white print-border print-text">
                                    Выход
                                </td>
                                <template
                                    v-for="v in recipe.variants"
                                    :key="'out-' + v.id"
                                >
                                    <td
                                        class="border border-[#2b394e] px-2 py-2.5 text-center font-mono text-[#64748b] print-border">
                                        —
                                    </td>
                                    <td
                                        class="border border-[#2b394e] px-2 py-2.5 text-center font-mono print-border align-middle">
                                        <span
                                            class="inline-block max-w-[220px] whitespace-normal px-2.5 py-1 rounded-lg bg-[#10a37f]/20 text-[#13b890] border border-[#10a37f]/40 text-xs leading-snug print-tag"
                                        >
                                            {{ v.output_weight }}
                                        </span>
                                    </td>
                                </template>
                            </tr>
                        </tbody>
                    </table>
                </div>

                <!-- Примечания / сноски -->
                <div
                    v-if="recipe.footnotes"
                    class="mb-6 px-4 py-2.5 rounded-lg bg-[#182130] border border-[#2b394e] text-xs text-[#94a3b8] italic print-text"
                >
                    {{ recipe.footnotes }}
                </div>

                <!-- Текстовые блоки ТТК -->
                <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6 text-xs leading-relaxed">
                    <div class="p-4 rounded-xl bg-[#151e29] border border-[#2b394e] print-box">
                        <div class="mb-2">
                            <span
                                class="px-2.5 py-0.5 rounded-full text-[11px] font-semibold uppercase tracking-wider bg-[#10a37f]/15 text-[#13b890] border border-[#10a37f]/35 print-tag"
                            >
                                Технология приготовления
                            </span>
                        </div>
                        <div class="whitespace-pre-line text-[#cbd5e1] print-text">
                            {{ recipe.technology || '—' }}
                        </div>
                    </div>

                    <div class="p-4 rounded-xl bg-[#151e29] border border-[#2b394e] print-box">
                        <div class="mb-2">
                            <span
                                class="px-2.5 py-0.5 rounded-full text-[11px] font-semibold uppercase tracking-wider bg-[#6366f1]/15 text-[#a5b4fc] border border-[#6366f1]/35 print-tag"
                            >
                                Требования к качеству
                            </span>
                        </div>
                        <div class="whitespace-pre-line text-[#cbd5e1] print-text">
                            {{ recipe.quality_requirements || '—' }}
                        </div>
                    </div>
                </div>




                <!-- Таблица КБЖУ (рассчитанная для каждой колонки) -->
                <div v-if="nutritionRows.length">
                    <div class="flex items-center justify-between gap-2 mb-2.5">
                        <span
                            class="px-2.5 py-0.5 rounded-full text-[11px] font-semibold uppercase tracking-wider bg-[#222e42] text-[#e2e8f0] border border-[#364761] print-tag"
                        >
                            Пищевая и энергетическая ценность (на выход блюда)
                        </span>
                    </div>
                    <div class="overflow-x-auto rounded-xl border border-[#2b394e] bg-[#151e29] print-border">
                        <table class="w-full border-collapse text-xs">
                            <thead>
                                <tr class="bg-[#222e42] text-[#cbd5e1] print-th">
                                    <th class="border border-[#2b394e] px-3.5 py-2 text-left font-medium print-border">
                                        Колонка
                                    </th>
                                    <th
                                        class="border border-[#2b394e] px-2 py-2 text-center w-24 font-medium print-border">
                                        Выход
                                    </th>
                                    <th
                                        class="border border-[#2b394e] px-2 py-2 text-center w-24 font-medium print-border">
                                        Белки
                                    </th>
                                    <th
                                        class="border border-[#2b394e] px-2 py-2 text-center w-24 font-medium print-border">
                                        Жиры
                                    </th>
                                    <th
                                        class="border border-[#2b394e] px-2 py-2 text-center w-28 font-medium print-border">
                                        Углеводы
                                    </th>
                                    <th
                                        class="border border-[#2b394e] px-2 py-2 text-center w-24 font-medium text-[#13b890] print-border print-text">
                                        Ккал
                                    </th>
                                </tr>
                            </thead>
                            <tbody>
                                <tr
                                    v-for="n in nutritionRows"
                                    :key="n.id"
                                    class="hover:bg-[#1c2636] transition-colors"
                                >
                                    <td class="border border-[#2b394e] px-3.5 py-2 print-border">
                                        <span
                                            class="px-2 py-0.5 rounded-full bg-[#222e42] text-[#94a3b8] border border-[#364761] font-mono print-tag"
                                        >
                                            {{ n.category }} колонка
                                        </span>
                                    </td>
                                    <td class="border border-[#2b394e] px-2 py-2 text-center font-mono print-border">
                                        {{ n.output_weight }}
                                    </td>
                                    <td
                                        class="border border-[#2b394e] px-2 py-2 text-center font-mono text-[#60a5fa] print-border print-text">
                                        {{ n.proteins_total }}
                                    </td>
                                    <td
                                        class="border border-[#2b394e] px-2 py-2 text-center font-mono text-[#fbbf24] print-border print-text">
                                        {{ n.fats_total }}
                                    </td>
                                    <td
                                        class="border border-[#2b394e] px-2 py-2 text-center font-mono text-[#c084fc] print-border print-text">
                                        {{ n.carbs_total }}
                                    </td>
                                    <td
                                        class="border border-[#2b394e] px-2 py-2 text-center font-mono font-semibold print-border">
                                        <span
                                            class="px-2.5 py-0.5 rounded-full bg-[#10a37f]/20 text-[#13b890] border border-[#10a37f]/40 print-tag"
                                        >
                                            {{ n.calories }}
                                        </span>
                                    </td>
                                </tr>
                            </tbody>
                        </table>
                    </div>
                </div>
            </div>
        </div>
    </Dialog>
</template>
