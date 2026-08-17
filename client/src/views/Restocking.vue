<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.description') }}</p>
    </div>

    <div v-if="loading" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else>
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.budget') }}</h3>
        </div>
        <div class="budget-controls">
          <input
            type="range"
            min="0"
            max="150000"
            step="1000"
            v-model.number="budget"
            class="budget-range"
          />
          <input
            type="number"
            min="0"
            max="150000"
            step="1000"
            v-model.number="budget"
            class="budget-number"
          />
          <span class="budget-display">{{ formattedBudget }}</span>
        </div>
      </div>

      <div class="stats-grid">
        <div class="stat-card">
          <div class="stat-label">{{ t('restocking.budget') }}</div>
          <div class="stat-value">{{ formattedBudget }}</div>
        </div>
        <div class="stat-card info">
          <div class="stat-label">{{ t('restocking.allocated') }}</div>
          <div class="stat-value">{{ formatCurrency(allocated, currentCurrency) }}</div>
        </div>
        <div class="stat-card" :class="remainingBudget === 0 ? 'danger' : 'success'">
          <div class="stat-label">{{ t('restocking.remainingBudget') }}</div>
          <div class="stat-value">{{ formatCurrency(remainingBudget, currentCurrency) }}</div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.recommendations') }}</h3>
          <span v-if="recommendations.length" class="items-selected">
            {{ t('restocking.itemsSelected', { n: recommendations.length }) }}
          </span>
        </div>

        <div v-if="!hasShortfallItems" class="empty-state">{{ t('restocking.noShortfall') }}</div>
        <div v-else-if="recommendations.length === 0" class="empty-state">{{ t('restocking.noBudget') }}</div>
        <div v-else class="table-container">
          <table>
            <thead>
              <tr>
                <th>{{ t('restocking.columns.sku') }}</th>
                <th>{{ t('restocking.columns.name') }}</th>
                <th>{{ t('restocking.columns.currentStock') }}</th>
                <th>{{ t('restocking.columns.forecasted') }}</th>
                <th>{{ t('restocking.columns.shortfall') }}</th>
                <th>{{ t('restocking.columns.unitCost') }}</th>
                <th>{{ t('restocking.columns.recommendedQty') }}</th>
                <th>{{ t('restocking.columns.lineTotal') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in recommendations" :key="row.item_sku">
                <td><strong>{{ row.item_sku }}</strong></td>
                <td>{{ row.item_name }}</td>
                <td>{{ row.current_stock }}</td>
                <td>{{ row.forecasted_demand }}</td>
                <td>{{ row.shortfall }}</td>
                <td>{{ formatCurrencyWithDecimals(row.unit_cost, currentCurrency, 2) }}</td>
                <td><strong>{{ row.qty }}</strong></td>
                <td>{{ formatCurrency(row.lineTotal, currentCurrency) }}</td>
              </tr>
            </tbody>
            <tfoot>
              <tr>
                <td colspan="6"><strong>{{ t('restocking.totals') }}</strong></td>
                <td><strong>{{ totalQty }}</strong></td>
                <td><strong>{{ formatCurrency(allocated, currentCurrency) }}</strong></td>
              </tr>
            </tfoot>
          </table>
        </div>

        <div class="place-order-row">
          <button
            class="place-order-btn"
            :disabled="recommendations.length === 0 || placing"
            @click="placeOrder"
          >
            {{ placing ? t('restocking.placing') : t('restocking.placeOrder') }}
          </button>
        </div>

        <div v-if="orderSuccess" class="success-banner">
          {{ t('restocking.orderPlaced', { number: orderSuccess.order_number }) }}
          <router-link to="/orders">{{ t('nav.orders') }}</router-link>
        </div>
        <div v-if="orderError" class="error">{{ t('restocking.orderFailed') }}</div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'
import { formatCurrency, formatCurrencyWithDecimals } from '../utils/currency'

const { t, currentCurrency } = useI18n()

const loading = ref(true)
const error = ref(null)
const forecasts = ref([])

const budget = ref(50000)
const placing = ref(false)
const orderSuccess = ref(null)
const orderError = ref(false)

const formattedBudget = computed(() => formatCurrency(budget.value, currentCurrency.value))

const hasShortfallItems = computed(() =>
  forecasts.value.some(f => f.forecasted_demand - f.current_stock > 0)
)

// Greedy allocation: rank items by largest shortfall (forecast − stock) so the biggest
// gaps are covered first, then give each item min(shortfall, what the remaining budget
// affords). Items that get 0 units are dropped.
const recommendations = computed(() => {
  const withShortfall = forecasts.value
    .map(f => ({ ...f, shortfall: f.forecasted_demand - f.current_stock }))
    .filter(f => f.shortfall > 0)
    .sort((a, b) => b.shortfall - a.shortfall)

  let remaining = budget.value
  const rows = []

  for (const item of withShortfall) {
    const affordableQty = Math.floor(remaining / item.unit_cost)
    const qty = Math.min(item.shortfall, affordableQty)
    if (qty <= 0) continue
    const lineTotal = qty * item.unit_cost
    remaining -= lineTotal
    rows.push({ ...item, qty, lineTotal })
  }

  return rows
})

const allocated = computed(() => recommendations.value.reduce((sum, r) => sum + r.lineTotal, 0))
const remainingBudget = computed(() => budget.value - allocated.value)
const totalQty = computed(() => recommendations.value.reduce((sum, r) => sum + r.qty, 0))

const loadForecasts = async () => {
  loading.value = true
  error.value = null
  try {
    forecasts.value = await api.getDemandForecasts()
  } catch (err) {
    error.value = 'Failed to load demand forecasts'
    console.error(err)
  } finally {
    loading.value = false
  }
}

const placeOrder = async () => {
  placing.value = true
  orderSuccess.value = null
  orderError.value = false
  try {
    const payload = {
      items: recommendations.value.map(r => ({
        sku: r.item_sku,
        name: r.item_name,
        quantity: r.qty,
        unit_price: r.unit_cost
      })),
      budget: budget.value
    }
    orderSuccess.value = await api.createRestockingOrder(payload)
  } catch (err) {
    orderError.value = true
    console.error(err)
  } finally {
    placing.value = false
  }
}

onMounted(() => loadForecasts())
</script>

<style scoped>
.budget-controls {
  display: flex;
  align-items: center;
  gap: 1rem;
  flex-wrap: wrap;
}

.budget-range {
  flex: 1;
  min-width: 200px;
  accent-color: #2563eb;
}

.budget-range::-webkit-slider-thumb {
  background: #2563eb;
}

.budget-range::-moz-range-thumb {
  background: #2563eb;
}

.budget-range::-webkit-slider-runnable-track {
  background: #2563eb;
}

.budget-number {
  padding: 0.4rem 0.75rem;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  font-size: 0.813rem;
  color: #0f172a;
  background: white;
  font-weight: 500;
  width: 120px;
}

.budget-number:focus {
  outline: none;
  border-color: #3b82f6;
}

.budget-display {
  font-size: 1.125rem;
  font-weight: 700;
  color: #0f172a;
  min-width: 100px;
  text-align: right;
}

.items-selected {
  font-size: 0.875rem;
  color: #64748b;
  font-weight: 500;
}

.empty-state {
  padding: 2rem;
  text-align: center;
  color: #64748b;
  font-size: 0.938rem;
}

tfoot td {
  border-top: 2px solid #e2e8f0;
  padding-top: 0.75rem;
}

.place-order-row {
  display: flex;
  justify-content: flex-end;
  margin-top: 1.25rem;
}

.place-order-btn {
  background: #2563eb;
  color: white;
  border: none;
  padding: 0.625rem 1.5rem;
  border-radius: 6px;
  font-size: 0.938rem;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.2s;
}

.place-order-btn:hover:not(:disabled) {
  background: #1d4ed8;
}

.place-order-btn:disabled {
  background: #cbd5e1;
  cursor: not-allowed;
}

.success-banner {
  background: #f0fdf4;
  border: 1px solid #bbf7d0;
  color: #166534;
  padding: 1rem;
  border-radius: 8px;
  margin-top: 1rem;
  font-size: 0.938rem;
  display: flex;
  gap: 0.5rem;
}

.success-banner a {
  color: #2563eb;
  font-weight: 600;
}
</style>
