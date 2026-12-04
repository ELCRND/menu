<script setup>
defineProps({
    recipe: { type: Object, required: true }
})

const emit = defineEmits(['select', 'toggle-favorite'])
</script>

<template>
    <div
        @click="emit('select')"
        class="@container group cursor-pointer flex flex-col justify-between rounded-2xl border border-[#3f4752] bg-linear-to-bl from-[#263449]/75 via-[#1e293a]/50 to-[#17202e]/30 pt-2 pb-3 px-4 hover:border-[#10a37f]  transition-colors duration-150"
    >
        <div class="flex flex-col flex-1 overflow-hidden">
            <!-- Верхняя строка: Номер ТТК, статус проверки и избранное -->
            <div class="pb-2.5  flex items-center justify-between gap-2 mb-3 border-b border-[#2b394e]/80">
                <div class="flex items-center gap-1.5 min-w-0">
                    <span
                        class="h-7 px-3 rounded-full bg-[#10a37f]/15 border border-[#13b890]/35 text-[#13b890] font-mono text-[13px] @[360px]:text-[14px] @[450px]:text-[15px] font-semibold inline-flex items-center shrink-0"
                    >
                        № {{ recipe.ttk_code }}
                    </span>

                    <!-- Зеленая галочка проверки -->
                    <span
                        v-if="recipe.is_checked"
                        title="ТТК проверена"
                        class="w-7 h-7 rounded-full bg-[#10a37f]/15 border border-[#13b890]/35 text-[#13b890] inline-flex items-center justify-center shrink-0"
                    >
                        <i class="pi pi-check text-xs font-bold"></i>
                    </span>
                </div>

                <button
                    type="button"
                    @click.stop="emit('toggle-favorite')"
                    aria-label="Добавить в избранное"
                    class="w-8 h-8 rounded-full border flex items-center justify-center transition-colors cursor-pointer shrink-0"
                    :class="recipe.is_favorite
                        ? 'bg-[#f59e0b]/20 border-[#f59e0b]/45 text-[#fbbf24]'
                        : 'bg-[#182130] border-[#364761] text-[#8a99ad] hover:text-white hover:border-[#10a37f]'"
                >
                    <i
                        :class="recipe.is_favorite ? 'pi pi-star-fill' : 'pi pi-star'"
                        class="text-xs"
                    ></i>
                </button>
            </div>

            <!-- Название блюда -->
            <h3
                class="text-[15px] @[360px]:text-[16px] @[450px]:text-[17px] font-semibold text-white leading-snug mb-1.5 group-hover:text-[#13b890] transition-colors">
                {{ recipe.title }}
            </h3>

            <!-- Краткая технология -->
            <p
                class=" flex-1  overflow-hidden text-[12px]  @[360px]:text-[13px] @[450px]:text-[14px]  text-[#8a99ad] leading-relaxed ">
                {{ recipe.technology || 'Описание технологии не указано.' }}
            </p>
        </div>

        <div>
            <!-- Единый ряд тегов одинаковой высоты (h-6) -->
            <div class="flex flex-wrap items-center gap-1.5 my-3">
                <span
                    v-if="recipe.section"
                    :title="recipe.section"
                    class="max-w-24  @[280px]:max-w-34 @[360px]:max-w-40 @[370px]:max-w-70 py-0.5 px-2.5 rounded-full text-[11px] @[360px]:text-[12px] @[450px]:text-[13px] font-medium bg-[#a855f7]/15 text-[#c084fc] border border-[#a855f7]/35 truncate"
                >
                    {{ recipe.section }}
                </span>

                <span
                    v-if="recipe.variants?.length"
                    :title="`Выход: ${recipe.variants[recipe.variants.length - 1]?.output_weight} г`"
                    class="py-0.5 px-2.5 rounded-full text-[11px] @[360px]:text-[12px] @[450px]:text-[13px] font-mono bg-[#6366f1]/15 text-[#a5b4fc] border border-[#6366f1]/35 inline-flex items-center gap-1  "
                >
                    <i class="pi pi-box text-[10px] shrink-0"></i>
                    <span class="truncate">{{ recipe.variants[recipe.variants.length - 1]?.output_weight }} г</span>
                </span>

                <span
                    v-if="recipe.nutrition?.[0]?.calories"
                    class="py-0.5 px-2.5 rounded-full text-[11px] @[360px]:text-[12px] @[450px]:text-[13px] font-mono bg-[#f59e0b]/15 text-[#fbbf24] border border-[#f59e0b]/35 inline-flex items-center gap-1 shrink-0"
                >
                    <i class="pi pi-bolt text-[10px] shrink-0"></i>
                    {{ recipe.nutrition[0].calories }} ккал
                </span>
            </div>

            <!-- Нижний футер с выраженной кнопкой -->
            <div class="pt-3 border-t border-[#2b394e]/80 flex items-center justify-between gap-2">
                <span
                    class="h-8 px-3.5 rounded-2xl bg-[#222e42] group-hover:bg-[#10a37f] text-[#cbd5e1] group-hover:text-white border border-[#364761] group-hover:border-[#10a37f] text-[12px] @[360px]:text-[13px] @[450px]:text-[14px] font-semibold inline-flex items-center gap-1.5 transition-colors"
                >
                    <i class="pi pi-table text-xs"></i>
                    Открыть ТТК
                </span>

                <span class="text-[11px] font-mono text-[#64748b] group-hover:text-[#94a3b8] transition-colors">
                    ID:{{ recipe.id }}
                </span>
            </div>
        </div>
    </div>
</template>
