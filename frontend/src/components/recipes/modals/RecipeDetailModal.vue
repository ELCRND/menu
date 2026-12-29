<script setup>
import { ref, computed } from 'vue'
import Dialog from 'primevue/dialog'
import Button from 'primevue/button'

import {
    Document,
    Packer,
    Paragraph,
    Table,
    TableRow,
    TableCell,
    WidthType,
    BorderStyle,
    AlignmentType,
    TextRun
} from 'docx'
import { saveAs } from 'file-saver'

defineProps({
    closeOnEscape: {
        type: Boolean,
        default: true
    }
})

const recipe = defineModel('recipe', { default: null })

// Добавлено событие open-recipe на случай, если родитель управляет стеком модалок
const emit = defineEmits(['verified', 'open-recipe'])

const isConfirming = ref(false)


// Разбивает название на обычный текст и кликабельные номера ТТК (например, "Соус № 123")
function parseNameParts(name) {
    if (!name) return []

    const tokenPattern = '[0-9А-Яа-яЁёA-Za-z/-]+(?:[.,][0-9А-Яа-яЁёA-Za-z/-]+)*'
    const regex = new RegExp(`(№\\s*${tokenPattern})`, 'g')
    const isNumberRegex = new RegExp(`^№\\s*${tokenPattern}$`)

    return name
        .split(regex)
        .filter(Boolean)
        .map(part => {
            const isNumber = isNumberRegex.test(part)
            return {
                text: part,
                isNumber,
                code: isNumber ? part.replace(/^№\s*/, '').trim() : null
            }
        })
}

function handleCodeClick(code) {
    if (!code) return
    emit('open-recipe', code)
}


// Сбор строк таблицы закладки сырья с поддержкой альтернатив (options)
const rows = computed(() => {
    if (!recipe.value?.variants?.length) return []
    const variants = recipe.value.variants

    const allRows = []
    const seen = new Set()

    const variantMaps = variants.map(v => {
        const map = new Map()
        const counters = new Map()

        for (const slot of (v.ingredients || [])) {
            const isInter = Boolean(slot.is_intermediate)
            const isAccomp = Boolean(slot.is_accompaniment)
            // Ключ строим по слоту и базовому имени, чтобы одинаковые позиции в колонках I, II, III склеивались
            const baseKey = `${slot.slot_name || slot.name}__${isInter}__${isAccomp}`

            const occurrence = counters.get(baseKey) || 0
            counters.set(baseKey, occurrence + 1)

            const uniqueKey = `${baseKey}__${occurrence}`
            map.set(uniqueKey, slot)

            if (!seen.has(uniqueKey)) {
                seen.add(uniqueKey)
                allRows.push({
                    uniqueKey,
                    slot_name: slot.slot_name,
                    name: slot.name,
                    order: slot.item_order ?? slot.order ?? 999,
                    is_intermediate: isInter,
                    is_accompaniment: isAccomp
                })
            }
        }
        return map
    })

    allRows.sort((a, b) => a.order - b.order)

    return allRows.map(row => {
        // Берем список опций из первого варианта, где этот слот заполнен
        const sampleSlot = variantMaps.map(m => m.get(row.uniqueKey)).find(Boolean)
        const baseOptions = sampleSlot?.options?.length
            ? sampleSlot.options
            : [{ id: 'single', name: row.name, gross_weight: sampleSlot?.gross_weight, net_weight: sampleSlot?.net_weight, is_default: true }]

        // Формируем строки опций для названия
        const optionItems = baseOptions.map((opt, idx) => ({
            id: opt.id ?? idx,
            name: opt.name,
            nameParts: parseNameParts(opt.name),
            is_default: Boolean(opt.is_default),
            isAlternative: idx > 0
        }))

        return {
            name: row.name,
            slot_name: row.slot_name,
            hasAlternatives: optionItems.length > 1,
            optionItems,
            is_intermediate: row.is_intermediate,
            is_accompaniment: row.is_accompaniment,
            cells: variantMaps.map(map => {
                const slot = map.get(row.uniqueKey)
                if (!slot) {
                    return optionItems.map(() => ({ gross: '—', net: '—' }))
                }

                const slotOptions = slot.options?.length
                    ? slot.options
                    : [{ gross_weight: slot.gross_weight, net_weight: slot.net_weight }]

                return optionItems.map((_, idx) => {
                    const opt = slotOptions[idx]
                    return {
                        gross: opt?.gross_weight ?? '—',
                        net: opt?.net_weight ?? '—'
                    }
                })
            })
        }
    })
})


// Расчет КБЖУ для каждой колонки (I, II, III)
const nutritionRows = computed(() => {
    const nutList = recipe.value?.nutrition || []
    const variants = recipe.value?.variants || []
    if (!nutList.length || !variants.length) return []

    const fallbackNut = nutList[0]
    const fallbackWeight = Number(fallbackNut.output_weight) || 100

    return variants.map(v => {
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

async function exportToWord() {
    if (!recipe.value) return

    const variants = recipe.value.variants || []

    // Строгие черные границы (0.5 pt = size: 4)
    const borders = {
        top: { style: BorderStyle.SINGLE, size: 4, color: '000000' },
        bottom: { style: BorderStyle.SINGLE, size: 4, color: '000000' },
        left: { style: BorderStyle.SINGLE, size: 4, color: '000000' },
        right: { style: BorderStyle.SINGLE, size: 4, color: '000000' }
    }

    // Вспомогательная функция создания ячейки таблицы
    const createCell = (text, options = {}) => {
        return new TableCell({
            borders,
            columnSpan: options.colSpan || 1,
            rowSpan: options.rowSpan || 1,
            verticalAlign: 'center',
            margins: { top: 80, bottom: 80, left: 120, right: 120 },
            children: [
                new Paragraph({
                    alignment: options.align || AlignmentType.LEFT,
                    children: [
                        new TextRun({
                            text: String(text ?? '—'),
                            bold: options.bold || false,
                            italics: options.italic || false,
                            font: 'Times New Roman',
                            size: options.fontSize || 22 // 11 pt
                        })
                    ]
                })
            ]
        })
    }

    // Вспомогательная функция для многострочного текста (сохраняет переносы строк \n)
    const createTextParagraphs = (text, isItalic = false) => {
        const content = text ? String(text).trim() : '—'
        return content.split('\n').map(
            line =>
                new Paragraph({
                    alignment: AlignmentType.JUSTIFIED,
                    spacing: { after: 100 },
                    children: [
                        new TextRun({
                            text: line.trim(),
                            italics: isItalic,
                            font: 'Times New Roman',
                            size: 22
                        })
                    ]
                })
        )
    }

    // 1. Шапка таблицы закладки сырья (2 строки)
    const headerRow1 = new TableRow({
        tableHeader: true,
        children: [
            createCell('Наименование сырья и продуктов', { rowSpan: 2, bold: true }),
            ...variants.map(v =>
                createCell(`${v.category} колонка`, {
                    colSpan: 2,
                    bold: true,
                    align: AlignmentType.CENTER
                })
            )
        ]
    })

    const headerRow2 = new TableRow({
        tableHeader: true,
        children: variants.flatMap(() => [
            createCell('Брутто, г', { bold: true, align: AlignmentType.CENTER, fontSize: 20 }),
            createCell('Нетто, г', { bold: true, align: AlignmentType.CENTER, fontSize: 20 })
        ])
    })

    // 2. Строки ингредиентов (с выводом альтернатив через "или")
    const bodyRows = rows.value.map(row => {
        const prefix = row.is_intermediate ? '   ' : ''

        const nameParagraphs = row.optionItems.map((opt, idx) => {
            const altPrefix = idx > 0 ? 'или ' : prefix
            return new Paragraph({
                alignment: AlignmentType.LEFT,
                spacing: { after: idx < row.optionItems.length - 1 ? 40 : 0 },
                children: [
                    new TextRun({
                        text: `${altPrefix}${opt.name}`,
                        italics: row.is_intermediate || idx > 0,
                        font: 'Times New Roman',
                        size: 22
                    })
                ]
            })
        })

        const nameCell = new TableCell({
            borders,
            verticalAlign: 'center',
            margins: { top: 80, bottom: 80, left: 120, right: 120 },
            children: nameParagraphs
        })

        const weightCells = row.cells.flatMap(variantWeights => {
            const grossParagraphs = variantWeights.map((w, idx) =>
                new Paragraph({
                    alignment: AlignmentType.CENTER,
                    spacing: { after: idx < variantWeights.length - 1 ? 40 : 0 },
                    children: [
                        new TextRun({
                            text: String(w.gross ?? '—'),
                            font: 'Times New Roman',
                            size: 22
                        })
                    ]
                })
            )

            const netParagraphs = variantWeights.map((w, idx) =>
                new Paragraph({
                    alignment: AlignmentType.CENTER,
                    spacing: { after: idx < variantWeights.length - 1 ? 40 : 0 },
                    children: [
                        new TextRun({
                            text: String(w.net ?? '—'),
                            font: 'Times New Roman',
                            size: 22
                        })
                    ]
                })
            )

            return [
                new TableCell({
                    borders,
                    verticalAlign: 'center',
                    margins: { top: 80, bottom: 80, left: 120, right: 120 },
                    children: grossParagraphs
                }),
                new TableCell({
                    borders,
                    verticalAlign: 'center',
                    margins: { top: 80, bottom: 80, left: 120, right: 120 },
                    children: netParagraphs
                })
            ]
        })

        return new TableRow({
            children: [nameCell, ...weightCells]
        })
    })

    // 3. Строка "Выход"
    const outputRow = new TableRow({
        children: [
            createCell('Выход', { bold: true }),
            ...variants.flatMap(v => [
                createCell('—', { align: AlignmentType.CENTER }),
                createCell(v.output_weight, { bold: true, align: AlignmentType.CENTER })
            ])
        ]
    })

    const ingredientsTable = new Table({
        width: { size: 100, type: WidthType.PERCENTAGE },
        rows: [headerRow1, headerRow2, ...bodyRows, outputRow]
    })

    // Сборка элементов документа
    const docChildren = [
        new Paragraph({
            alignment: AlignmentType.CENTER,
            spacing: { after: 120 },
            children: [
                new TextRun({
                    text: `ТЕХНИКО-ТЕХНОЛОГИЧЕСКАЯ КАРТА № ${recipe.value.ttk_code}`,
                    bold: true,
                    font: 'Times New Roman',
                    size: 22
                })
            ]
        }),
        new Paragraph({
            alignment: AlignmentType.CENTER,
            spacing: { after: 240 },
            children: [
                new TextRun({
                    text: recipe.value.title,
                    bold: true,
                    font: 'Times New Roman',
                    size: 28
                })
            ]
        }),
        ingredientsTable
    ]

    // 4. Примечания / сноски (если заполнены)
    if (recipe.value.footnotes) {
        docChildren.push(
            new Paragraph({ spacing: { before: 150 } }),
            ...createTextParagraphs(recipe.value.footnotes, true)
        )
    }

    // 5. Технология приготовления
    docChildren.push(
        new Paragraph({
            spacing: { before: 240, after: 100 },
            children: [
                new TextRun({
                    text: 'Технология приготовления:',
                    bold: true,
                    font: 'Times New Roman',
                    size: 22
                })
            ]
        }),
        ...createTextParagraphs(recipe.value.technology)
    )

    // 6. Требования к качеству
    docChildren.push(
        new Paragraph({
            spacing: { before: 200, after: 100 },
            children: [
                new TextRun({
                    text: 'Требования к качеству:',
                    bold: true,
                    font: 'Times New Roman',
                    size: 22
                })
            ]
        }),
        ...createTextParagraphs(recipe.value.quality_requirements)
    )

    // 7. Таблица КБЖУ (если есть)
    if (nutritionRows.value.length) {
        docChildren.push(
            new Paragraph({
                spacing: { before: 240, after: 120 },
                children: [
                    new TextRun({
                        text: 'Пищевая и энергетическая ценность (на выход блюда):',
                        bold: true,
                        font: 'Times New Roman',
                        size: 22
                    })
                ]
            })
        )

        const nutHeader = new TableRow({
            tableHeader: true,
            children: ['Колонка', 'Выход', 'Белки', 'Жиры', 'Углеводы', 'Ккал'].map(title =>
                createCell(title, { bold: true, align: AlignmentType.CENTER })
            )
        })

        const nutBody = nutritionRows.value.map(
            n =>
                new TableRow({
                    children: [
                        createCell(`${n.category} колонка`, { align: AlignmentType.CENTER }),
                        createCell(n.output_weight, { align: AlignmentType.CENTER }),
                        createCell(n.proteins_total, { align: AlignmentType.CENTER }),
                        createCell(n.fats_total, { align: AlignmentType.CENTER }),
                        createCell(n.carbs_total, { align: AlignmentType.CENTER }),
                        createCell(n.calories, { bold: true, align: AlignmentType.CENTER })
                    ]
                })
        )

        docChildren.push(
            new Table({
                width: { size: 100, type: WidthType.PERCENTAGE },
                rows: [nutHeader, ...nutBody]
            })
        )
    }

    const doc = new Document({
        sections: [
            {
                properties: {
                    page: {
                        margin: { top: 850, bottom: 850, left: 1134, right: 850 } // Поля по ГОСТ (1.5 см, слева 2 см)
                    }
                },
                children: docChildren
            }
        ]
    })

    const blob = await Packer.toBlob(doc)
    // Очистка имени файла от запрещенных символов (/, \, :, * и т.д.)
    const safeTitle = String(recipe.value.title || 'Рецепт').replace(/[\\/:*?"<>|]/g, '_')
    saveAs(blob, `ТТК_${recipe.value.ttk_code}_${safeTitle}.docx`)
}

</script>

<template>
    <Dialog
        v-if="recipe"
        :visible="!!recipe"
        :closeOnEscape="closeOnEscape"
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
            <div class=" gap-4 border-b border-[#2b394e] px-6 py-4 bg-[#182130] print-header">
                <div class="flex ">
                    <div class="flex h-fit flex-wrap gap-1.5">
                        <span
                            class="px-2.5 py-0.5 rounded-full text-xs font-mono font-semibold bg-[#10a37f]/15 text-[#13b890] border border-[#10a37f]/35 print-tag"
                        >
                            ТТК № {{ recipe.ttk_code }}
                        </span>
                        <span
                            v-if="recipe.section"
                            class="max-w-32 truncate px-2.5 py-0.5 rounded-full text-xs font-medium bg-[#a855f7]/15 text-[#c084fc] border border-[#a855f7]/35 print-tag"
                        >
                            {{ recipe.section }}
                        </span>
                        <span
                            class="px-2.5 py-0.5 rounded-full text-xs font-mono bg-[#10a37f]/15 text-[#13b890] border border-[#10a37f]/35 no-print"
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

                    <div class="h-10 ml-auto flex items-center gap-3 no-print shrink-0">
                        <Button
                            label="В Word"
                            icon="pi pi-file-word"
                            class="h-full !bg-[#1f57ac] !border-[#206fe6] hover:!bg-[#306cc5] !text-[#F3F4F6]"
                            @click="exportToWord"
                        />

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

                <h2 class="mt-6 text-base sm:text-2xl font-semibold text-white print-title">
                    {{ recipe.title }}
                </h2>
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
                                :class="[
                                    row.is_intermediate ? 'italic text-[#888888]' : ''
                                ]"
                                class="hover:bg-[#1c2636] transition-colors align-top"
                            >
                                <td class="border border-[#2b394e]  py-2 print-border">
                                    <div class="flex flex-col gap-1">
                                        <div
                                            v-for="(opt, oIdx) in row.optionItems"
                                            :key="opt.id"
                                            class="min-h-[22px] flex items-center gap-1.5 pl-4"
                                            :class="[
                                                row.is_intermediate && !row.is_accompaniment ? 'pl-2' : '',
                                                row.is_accompaniment ? 'text-[#34d399]/80 print-text' : '',
                                                oIdx > 0 ? 'text-[#cbd5e1] pl-3 border-t border-[#2b394e]/50 pt-1' : ''
                                            ]"
                                        >
                                            <span
                                                v-if="oIdx > 0"
                                                class="text-[11px] pl-2.5 italic text-[#64748b] shrink-0"
                                            >
                                                или
                                            </span>
                                            <span>
                                                <template
                                                    v-for="(part, pIdx) in opt.nameParts"
                                                    :key="pIdx"
                                                >
                                                    <button
                                                        v-if="part.isNumber"
                                                        type="button"
                                                        @click.stop="handleCodeClick(part.code)"
                                                        title="Открыть связанную ТТК"
                                                        class="inline-flex items-center px-1.5 py-0.5 mx-0.5 rounded bg-[#10a37f]/20 hover:bg-[#10a37f]/35 text-[#34d399] border border-[#10a37f]/45 font-mono text-[11px] cursor-pointer print-tag transition-colors"
                                                    >
                                                        {{ part.text }}
                                                    </button>
                                                    <span v-else>{{ part.text }}</span>
                                                </template>
                                            </span>
                                        </div>
                                    </div>
                                </td>

                                <template
                                    v-for="(variantWeights, cIdx) in row.cells"
                                    :key="cIdx"
                                >
                                    <!-- Колонка Брутто -->
                                    <td
                                        class="border border-[#2b394e] py-2 text-center font-mono print-border print-text text-[#94a3b8]"
                                        :class="row.is_intermediate && !row.is_accompaniment ? 'text-[#64748b]' : ''"
                                    >
                                        <div class="flex flex-col gap-1">
                                            <div
                                                v-for="(w, wIdx) in variantWeights"
                                                :key="wIdx"
                                                class="min-h-[22px] flex items-center justify-center"
                                                :class="wIdx > 0 ? 'border-t border-[#2b394e]/50 pt-1' : ''"
                                            >

                                                {{ w.gross }}

                                            </div>
                                        </div>
                                    </td>

                                    <!-- Колонка Нетто -->
                                    <td
                                        class="border border-[#2b394e]  py-2 text-center font-mono text-white print-border print-text">
                                        <div class="flex flex-col gap-1 relative">



                                            <div
                                                v-for="(w, wIdx) in variantWeights"
                                                :key="wIdx"
                                                class="min-h-[22px] flex items-center justify-center before:absolute  before:w-7 before:h-5  before:print-tag before:bg-[#222e42] before:rounded before:border before:border-[#364761]/60"
                                                :class="wIdx > 0 ? 'border-t border-[#2b394e]/50 pt-1' : '', row.is_intermediate && !row.is_accompaniment ? 'text-[#888] bg-transparent' : ''"
                                            >
                                                <span class="relative z-1">
                                                    {{ w.net }}
                                                </span>
                                            </div>
                                        </div>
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
                                class="px-2.5 py-0.5 rounded-full text-[11px]  font-semibold uppercase tracking-wider bg-[#6366f1]/15 text-[#a5b4fc] border border-[#6366f1]/35 print-tag"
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
