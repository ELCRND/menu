<script setup>
defineProps({
    items: { type: Array, default: () => [] }
})
</script>

<template>
    <div class="p-5 space-y-3 no-print">
        <div
            v-for="item in items"
            :key="item.id"
            class="p-3.5 rounded-xl bg-[#151e29] border border-[#2b394e] flex flex-wrap items-center justify-between gap-4"
        >
            <div>
                <div class="flex items-center gap-2 mb-1">
                    <span class="px-2 py-0.5 rounded bg-[#f59e0b]/20 text-[#fbbf24] text-[11px] font-medium">
                        {{ item.meal_name }}
                    </span>
                    <span class="px-2 py-0.5 rounded bg-[#6366f1]/25 text-[#a5b4fc] font-mono text-[11px] font-bold">
                        {{ item.diet_code }}
                    </span>
                    <span class="px-2 py-0.5 rounded bg-[#10a37f]/15 text-[#13b890] font-mono text-xs">
                        №{{ item.ttk_code || item.base_recipe_number }}
                    </span>
                    <span class="text-xs font-semibold text-white">{{ item.recipe_title }}</span>
                </div>
                <div class="text-[11px] text-[#8a99ad] font-mono">
                    Колонка: {{ item.variant_category }} · Выход порции:
                    {{ Math.round(item.output_weight * item.portion_multiplier) }} г
                </div>
            </div>
        </div>
    </div>
</template>
