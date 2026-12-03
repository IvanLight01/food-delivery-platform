import { useEffect, useState } from 'react'
import { getOrders, changeOrderStatus, confirmOrderPayment } from '../services/api'
import OrderChat from './OrderChat'

function CookDashboard({ accessToken, onRefreshToken, onNewOrdersCountChange, currentUserId }) {
  // Список заказов повара
  const [orders, setOrders] = useState([])
  // Какая вкладка панели сейчас открыта
  const [activeTab, setActiveTab] = useState('active')
  // ID заказа, для которого сейчас выполняется действие
  const [processingOrderId, setProcessingOrderId] = useState(null)
  // Храним номер заказа с открытой перепиской
  const [openChatOrderId, setOpenChatOrderId] = useState(null)

  // Выполняем действие и при необходимости обновляем access-токен
  async function executeWithRefresh(apiAction) {
    try {
      return await apiAction(accessToken)
    } catch (err) {
      // Повторяем запрос только при истечении access-токена
      if (err.message !== 'ACCESS_TOKEN_INVALID') {
        throw err
      }

      const newToken = await onRefreshToken()

      // Повторяем исходное действие с новым токеном
      return await apiAction(newToken)
    }
  }

  // Обновляем конкретный заказ после ответа Django
  function updateOrder(updatedOrder) {
    setOrders((previousOrders) =>
      previousOrders.map((order) => (order.id === updatedOrder.id ? updatedOrder : order)),
    )
  }

  // Изменяем статус заказа
  async function handleChangeStatus(orderId, newStatus, cancellationReason = '') {
    setProcessingOrderId(orderId)
    setError('')

    try {
      const updatedOrder = await executeWithRefresh((token) =>
        changeOrderStatus(token, orderId, newStatus, cancellationReason),
      )

      updateOrder(updatedOrder)
    } catch (err) {
      setError(err.message)
    } finally {
      setProcessingOrderId(null)
    }
  }

  // Подтверждаем получение денег
  async function handleConfirmPayment(orderId) {
    setProcessingOrderId(orderId)
    setError('')

    try {
      const updatedOrder = await executeWithRefresh((token) => confirmOrderPayment(token, orderId))

      updateOrder(updatedOrder)
    } catch (err) {
      setError(err.message)
    } finally {
      setProcessingOrderId(null)
    }
  }

  // Состояния загрузки и ошибок
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    async function loadOrders() {
      try {
        let data

        try {
          // Сначала используем текущий access-токен
          data = await getOrders(accessToken)
        } catch (err) {
          // Если токен истёк, получаем новый и повторяем запрос
          if (err.message !== 'ACCESS_TOKEN_INVALID') {
            throw err
          }

          const newToken = await onRefreshToken()
          data = await getOrders(newToken)
        }

        setOrders(data)
      } catch (err) {
        setError(err.message)
      } finally {
        setLoading(false)
      }
    }

    if (accessToken) {
      // Загружаем заказы сразу после открытия панели
      loadOrders()

      // Повторяем загрузку каждые 20 секунд
      const intervalId = setInterval(loadOrders, 20000)

      // Останавливаем таймер при закрытии панели
      return () => clearInterval(intervalId)
    }
  }, [accessToken])

  // Перевод статусов Django на русский
  const statusNames = {
    NEW: '🆕 Новый',
    CONFIRMED: '✅ Подтверждён',
    COOKING: '👨‍🍳 Готовится',
    READY: '🍽️ Готов',
    DELIVERING: '🚚 Отправлен в доставку',
    COMPLETED: '✅ Завершён',
    CANCELLED: '❌ Отменён',
  }

  // Отбираем заказы для выбранной вкладки
  const filteredOrders = orders.filter((order) => {
    if (activeTab === 'completed') {
      return order.status === 'COMPLETED'
    }

    if (activeTab === 'cancelled') {
      return order.status === 'CANCELLED'
    }

    return !['COMPLETED', 'CANCELLED'].includes(order.status)
  })

  // Сколько заказов ещё не принято поваром
  const newOrdersCount = orders.filter((order) => order.status === 'NEW').length

  // Передаём количество новых заказов в App.jsx
  useEffect(() => {
    onNewOrdersCountChange(newOrdersCount)
  }, [newOrdersCount, onNewOrdersCountChange])

  return (
    <section className="cook-dashboard">
      <h2>
        👨‍🍳 Панель повара
        {newOrdersCount > 0 && <span className="cook-new-count">🔔 {newOrdersCount} новых</span>}
      </h2>

      {/* Переключение между группами заказов */}
      <div className="cook-tabs">
        <button
          type="button"
          onClick={() => setActiveTab('active')}
          className={activeTab === 'active' ? 'active' : ''}
        >
          Активные
        </button>

        <button
          type="button"
          onClick={() => setActiveTab('completed')}
          className={activeTab === 'completed' ? 'active' : ''}
        >
          Завершённые
        </button>

        <button
          type="button"
          onClick={() => setActiveTab('cancelled')}
          className={activeTab === 'cancelled' ? 'active' : ''}
        >
          Отменённые
        </button>
      </div>
      {loading && <p>Загружаем заказы...</p>}
      {error && <p role="alert">Ошибка: {error}</p>}

      {!loading && !error && filteredOrders.length === 0 && <p>Пока заказов нет.</p>}

      {!loading &&
        !error &&
        filteredOrders.map((order) => (
          <article key={order.id} className="cook-order">
            <h3>Заказ №{order.id}</h3>
            <p>
              Статус:{' '}
              <span className={`order-status status-${order.status.toLowerCase()}`}>
                {statusNames[order.status] || order.status}
              </span>
            </p>

            {/* Показываем причину отмены, если заказ отменён */}
            {order.status === 'CANCELLED' && order.cancellation_reason && (
              <p className="cook-cancellation-reason">
                ❗ Причина отмены: {order.cancellation_reason}
              </p>
            )}

            <p>Получение: {order.fulfillment_method === 'PICKUP' ? 'Самовывоз' : 'Доставка'}</p>

            {/* Информация о применённом промокоде */}
            {order.promo_code_snapshot && (
              <div className="order-discount">
                <p>Промокод: {order.promo_code_snapshot}</p>

                <p>Стоимость без скидки: {order.subtotal} ₽</p>

                <p className="discount-amount">Скидка: −{order.discount_amount} ₽</p>
              </div>
            )}

            {/* Сумма, которую необходимо получить с покупателя */}
            <p>
              <strong>К оплате: {order.total_price} ₽</strong>
            </p>

            {/* Открываем переписку с покупателем */}
            <button
              type="button"
              className="chat-toggle-button"
              aria-expanded={openChatOrderId === order.id}
              onClick={() => {
                setOpenChatOrderId((previousId) => (previousId === order.id ? null : order.id))
              }}
            >
              {openChatOrderId === order.id ? 'Закрыть чат' : '💬 Чат с покупателем'}
            </button>

            {/* Используем общий компонент чата */}
            {openChatOrderId === order.id && (
              <OrderChat
                key={order.id}
                orderId={order.id}
                accessToken={accessToken}
                currentUserId={currentUserId}
                onRefreshToken={onRefreshToken}
              />
            )}

            {/* Состав заказа */}
            <div className="cook-order-items">
              <strong>🍽️ Состав заказа:</strong>

              <ul>
                {order.items?.map((item) => (
                  <li key={item.id}>
                    {item.product_name} — {item.quantity} наб.
                  </li>
                ))}
              </ul>
            </div>

            {/* Адрес получения */}
            <p>
              📍 Адрес:{' '}
              {order.fulfillment_method === 'PICKUP'
                ? order.pickup_address_snapshot
                : order.delivery_address}
            </p>

            <p>
              Оплата:{' '}
              {order.payment_method === 'CARD' ? 'Картой при получении' : 'Наличными при получении'}
            </p>

            <p>Статус оплаты: {order.payment_status === 'PAID' ? 'Оплачен' : 'Не оплачен'}</p>

            {/* Управление заказом */}
            <div className="cook-order-actions">
              {/* Отмена заказа до начала приготовления */}
              {['NEW', 'CONFIRMED'].includes(order.status) && (
                <button
                  type="button"
                  className="cancel-order-button"
                  disabled={processingOrderId === order.id}
                  onClick={() => {
                    // Повар вводит причину отмены
                    const reason = window.prompt(`Укажите причину отмены заказа №${order.id}:`)

                    // Нажатие «Отмена» закрывает окно без изменений
                    if (reason === null) return

                    // Не разрешаем отправить пустую причину
                    if (!reason.trim()) {
                      window.alert('Причина отмены не может быть пустой.')
                      return
                    }

                    // Отправляем статус и причину в Django
                    handleChangeStatus(order.id, 'CANCELLED', reason.trim())
                  }}
                >
                  ❌ Отменить заказ
                </button>
              )}{' '}
              {order.status === 'NEW' && (
                <button
                  className="accept-order-button"
                  type="button"
                  disabled={processingOrderId === order.id}
                  onClick={() => handleChangeStatus(order.id, 'CONFIRMED')}
                >
                  ✅ Принять заказ
                </button>
              )}
              {order.status === 'CONFIRMED' && (
                <button
                  type="button"
                  disabled={processingOrderId === order.id}
                  onClick={() => handleChangeStatus(order.id, 'COOKING')}
                >
                  👨‍🍳 Начать готовить
                </button>
              )}
              {order.status === 'COOKING' && (
                <button
                  type="button"
                  disabled={processingOrderId === order.id}
                  onClick={() => handleChangeStatus(order.id, 'READY')}
                >
                  🍽️ Готово
                </button>
              )}
              {order.status === 'READY' && order.fulfillment_method === 'DELIVERY' && (
                <button
                  type="button"
                  disabled={processingOrderId === order.id}
                  onClick={() => handleChangeStatus(order.id, 'DELIVERING')}
                >
                  🚚 Отправлен в доставку
                </button>
              )}
              {order.payment_status === 'UNPAID' &&
                (order.fulfillment_method === 'PICKUP'
                  ? ['READY', 'COMPLETED'].includes(order.status)
                  : ['DELIVERING', 'COMPLETED'].includes(order.status)) && (
                  <button
                    type="button"
                    disabled={processingOrderId === order.id}
                    onClick={() => {
                      // Подтверждаем действие перед изменением финансового статуса
                      const confirmed = window.confirm(
                        `Подтвердить получение оплаты за заказ №${order.id}?`,
                      )

                      if (confirmed) {
                        handleConfirmPayment(order.id)
                      }
                    }}
                  >
                    💳 Оплата получена
                  </button>
                )}
            </div>
          </article>
        ))}
    </section>
  )
}

export default CookDashboard
