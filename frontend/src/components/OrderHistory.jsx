import { useEffect, useState, useRef } from 'react'
import { getOrders, cancelOrder, confirmOrderReceipt } from '../services/api'
import ReviewForm from './ReviewForm'
import OrderChat from './OrderChat'

// Переводим технические статусы Django для покупателя
const ORDER_STATUS_LABELS = {
  NEW: 'Новый',
  CONFIRMED: 'Подтверждён',
  COOKING: 'Готовится',
  READY: 'Готов к получению',
  DELIVERING: 'Отправлен в доставку',
  COMPLETED: 'Завершён',
  CANCELLED: 'Отменён',
}

// Компонент истории заказов покупателя
function OrderHistory({ accessToken, onRefreshToken, refreshKey, onReviewSaved, currentUserId }) {
  // Список заказов, полученных от Django
  const [orders, setOrders] = useState([])
  // Выполняется ли загрузка заказов
  const [isLoading, setIsLoading] = useState(false)
  // Сообщение об ошибке загрузки
  const [error, setError] = useState('')
  // ID заказа, который сейчас отменяется
  // null означает, что отмена не выполняется
  const [cancellingOrderId, setCancellingOrderId] = useState(null)
  // ID заказа, получение которого сейчас подтверждается
  const [receivingOrderId, setReceivingOrderId] = useState(null)
  // Защита от повторного запуска отмены заказа
  const isCancellingRef = useRef(false)
  // Номер актуального запроса истории заказов
  const latestRequestIdRef = useRef(0)
  // Ошибка при попытке отменить заказ
  const [cancelError, setCancelError] = useState('')
  // Сообщение об успешной отмене заказа
  const [cancelSuccess, setCancelSuccess] = useState('')
  // Время последней успешной загрузки истории
  const [lastUpdated, setLastUpdated] = useState(null)
  // Позиция заказа, для которой открыта форма отзыва
  const [selectedReviewItem, setSelectedReviewItem] = useState(null)
  // ID заказа, для которого сейчас открыт чат
  const [openChatOrderId, setOpenChatOrderId] = useState(null)

  // Загружаем историю заказов из Django
  async function loadOrders() {
    // Увеличиваем номер актуального запроса
    const requestId = ++latestRequestIdRef.current

    // Без Access Token запрос не отправляем
    // Если пользователь не авторизован, очищаем историю
    if (!accessToken) {
      setOrders([])
      setError('')
      setCancelError('')
      setCancelSuccess('')
      setLastUpdated(null)
      return
    }

    try {
      setIsLoading(true)
      setError('')

      // Результат запроса сохраним здесь
      let data

      try {
        // Первый запрос с текущим Access Token
        data = await getOrders(accessToken)
      } catch (err) {
        // Если ошибка не 401 — обновлять токен бессмысленно
        if (err.message !== 'ACCESS_TOKEN_INVALID') {
          throw err
        }

        // Получаем новый Access Token
        const newAccessToken = await onRefreshToken()

        // Если обновление не вернуло токен, повторять запрос нельзя
        if (!newAccessToken) {
          throw new Error('Не удалось обновить авторизацию')
        }

        // Повторяем запрос с обновлённым токеном
        data = await getOrders(newAccessToken)
      }
      // Сохраняем успешно полученные данные
      if (requestId === latestRequestIdRef.current) {
        setOrders(data)
        setLastUpdated(new Date())
      }
    } catch (err) {
      // Ошибку показывает только актуальный запрос
      if (requestId === latestRequestIdRef.current) {
        setError(err.message)
      }
    } finally {
      // Только актуальный запрос завершает загрузку
      if (requestId === latestRequestIdRef.current) {
        setIsLoading(false)
      }
    }
  }

  // Загружаем историю и периодически проверяем изменения
  useEffect(() => {
    if (!accessToken) return

    // Первая загрузка сразу после входа
    loadOrders()

    // Повторяем запрос каждые 20 секунд
    const intervalId = setInterval(() => {
      // Не отправляем лишние запросы из неактивной вкладки
      if (!document.hidden) {
        loadOrders()
      }
    }, 20000)

    // Останавливаем таймер при выходе или размонтировании компонента
    return () => clearInterval(intervalId)
  }, [accessToken, refreshKey])

  // Отменяем выбранный заказ
  async function handleCancelOrder(orderId) {
    // Если отмена уже выполняется, повторный вызов запрещён
    if (isCancellingRef.current) {
      return
    }
    // Спрашиваем покупателя, действительно ли он хочет отменить заказ
    const isConfirmed = window.confirm(`Вы уверены, что хотите отменить заказ №${orderId}?`)

    // Если нажали «Отмена», запрос в Django не отправляем
    if (!isConfirmed) {
      return
    }
    // Мгновенно блокируем повторные вызовы
    isCancellingRef.current = true

    try {
      // Запоминаем, какой заказ сейчас отменяется
      setCancellingOrderId(orderId)
      // Убираем предыдущую ошибку отмены
      setCancelError('')
      // Очищаем сообщение от предыдущей успешной отмены
      setCancelSuccess('')

      // Отправляем запрос на отмену в Django
      try {
        // Сначала пробуем отменить заказ с текущим токеном
        await cancelOrder(accessToken, orderId)
      } catch (err) {
        // Если ошибка не связана с JWT, передаём её внешнему catch
        if (err.message !== 'ACCESS_TOKEN_INVALID') {
          throw err
        }

        // Получаем новый Access Token
        const newAccessToken = await onRefreshToken()

        // Проверяем, что обновление прошло успешно
        if (!newAccessToken) {
          throw new Error('Не удалось обновить авторизацию')
        }

        // Повторяем отмену с новым токеном
        await cancelOrder(newAccessToken, orderId)
      }
      // Сообщаем покупателю об успешной отмене
      setCancelSuccess(`Заказ №${orderId} успешно отменён`)

      // После отмены получаем обновлённую историю
      await loadOrders()
    } catch (err) {
      // Показываем сообщение, если отменить заказ не удалось
      setCancelError(err.message)
    } finally {
      // Снимаем блокировку после успеха или ошибки
      isCancellingRef.current = false

      // Возвращаем обычное состояние кнопок
      setCancellingOrderId(null)
    }
  }

  // Покупатель подтверждает получение заказа
  async function handleConfirmReceipt(orderId) {
    const confirmed = window.confirm(`Вы действительно получили заказ №${orderId}?`)

    if (!confirmed) return

    setReceivingOrderId(orderId)
    setError('')

    try {
      let updatedOrder

      try {
        // Первая попытка с текущим токеном
        updatedOrder = await confirmOrderReceipt(accessToken, orderId)
      } catch (err) {
        if (err.message !== 'ACCESS_TOKEN_INVALID') {
          throw err
        }

        // Если токен истёк, обновляем его
        const newToken = await onRefreshToken()
        updatedOrder = await confirmOrderReceipt(newToken, orderId)
      }

      // Обновляем только изменённый заказ в React
      setOrders((previousOrders) =>
        previousOrders.map((order) => (order.id === updatedOrder.id ? updatedOrder : order)),
      )
    } catch (err) {
      setError(err.message)
    } finally {
      setReceivingOrderId(null)
    }
  }

  return (
    <section>
      <h2>История заказов</h2>

      {/* Кнопка для ручного обновления истории */}
      <button type="button" onClick={loadOrders} disabled={isLoading}>
        {isLoading ? 'Обновляем...' : 'Обновить историю'}
      </button>

      {/* Показываем сообщение, пока Django возвращает заказы */}
      {isLoading && <p role="status">⏳ Загружаем историю заказов...</p>}

      {/* Показываем ошибку загрузки истории */}
      {error && (
        <div role="alert">
          <p>❌ {error}</p>

          {/* Если заказы уже были загружены, предупреждаем об устаревших данных */}
          {orders.length > 0 && (
            <p>
              ⚠️ Показана ранее загруженная история. Данные могли измениться. Попробуйте обновить
              список.
            </p>
          )}
        </div>
      )}

      {/* Отдельное сообщение об ошибке отмены заказа */}
      {cancelError && <p role="alert">❌ Ошибка отмены заказа: {cancelError}</p>}

      {/* Сообщение об успешной отмене заказа */}
      {cancelSuccess && <p role="status">✅ {cancelSuccess}</p>}

      {/*  показываем количество заказов */}
      <p>Количество заказов: {orders.length}</p>

      {/* Показываем время последней успешной загрузки */}
      {lastUpdated && <p>Последнее обновление: {lastUpdated.toLocaleTimeString('ru-RU')}</p>}

      {/* Показываем сообщение, если загрузка завершилась успешно,
          но у пользователя пока нет заказов */}
      {!isLoading && !error && orders.length === 0 && (
        <p>🍕 У вас пока нет заказов. Выберите что-нибудь вкусное!</p>
      )}

      {/* Показываем каждый заказ из массива */}
      {orders.map((order) => (
        <article key={order.id} className="history-order">
          {/* Уникальный номер заказа */}
          <h3>Заказ №{order.id}</h3>
          {/* Дата и время создания заказа */}
          <p>Дата заказа: {new Date(order.created_at).toLocaleString('ru-RU')}</p>
          {/* Текущий статус из Django */}
          {/* Показываем понятное название статуса */}
          <p>
            Статус:{' '}
            <span className={`order-status status-${order.status.toLowerCase()}`}>
              {ORDER_STATUS_LABELS[order.status] ?? order.status}
            </span>
          </p>
          {/* Причина отмены, указанная сотрудником */}
          {order.status === 'CANCELLED' && order.cancellation_reason && (
            <p className="cook-cancellation-reason">
              ❗ Причина отмены: {order.cancellation_reason}
            </p>
          )}
          {/* Способ получения заказа */}
          <p>Получение: {order.fulfillment_method === 'PICKUP' ? '🏠 Самовывоз' : '🚚 Доставка'}</p>

          {/* Адрес сохраняется на момент оформления заказа */}
          <p>
            Адрес получения:{' '}
            {order.fulfillment_method === 'PICKUP'
              ? order.pickup_address_snapshot
              : order.delivery_address}
          </p>

          {/* Показываем скидку, если применялся промокод */}
          {order.promo_code_snapshot && (
            <div className="order-discount">
              <p>
                Промокод: <strong>{order.promo_code_snapshot}</strong>
              </p>

              <p>Стоимость без скидки: {order.subtotal} ₽</p>

              <p className="discount-amount">Скидка: −{order.discount_amount} ₽</p>
            </div>
          )}

          {/* Окончательная стоимость, рассчитанная Django */}
          <p>
            <strong>Итого: {order.total_price} ₽</strong>
          </p>

          {/* Способ оплаты */}
          <p>
            Способ оплаты:{' '}
            {order.payment_method === 'CARD'
              ? '💳 Картой при получении'
              : '💵 Наличными при получении'}
          </p>

          {/* Статус оплаты */}
          <p>Статус оплаты: {order.payment_status === 'PAID' ? '✅ Оплачен' : '⏳ Не оплачен'}</p>

          {/* Кнопка открытия и закрытия переписки */}
          <button
            type="button"
            className="chat-toggle-button"
            aria-expanded={openChatOrderId === order.id}
            onClick={() => {
              setOpenChatOrderId((previousId) => (previousId === order.id ? null : order.id))
            }}
          >
            {openChatOrderId === order.id ? 'Закрыть чат' : '💬 Чат с поваром'}
          </button>

          {/* Загружаем чат только выбранного заказа */}
          {openChatOrderId === order.id && (
            <OrderChat
              key={order.id}
              orderId={order.id}
              accessToken={accessToken}
              currentUserId={currentUserId}
              onRefreshToken={onRefreshToken}
            />
          )}

          {/* Покупатель подтверждает получение готового заказа */}
          {((order.fulfillment_method === 'PICKUP' && order.status === 'READY') ||
            (order.fulfillment_method === 'DELIVERY' && order.status === 'DELIVERING')) && (
            <button
              type="button"
              className="cancel-order-button"
              onClick={() => handleConfirmReceipt(order.id)}
              disabled={receivingOrderId !== null}
            >
              {receivingOrderId === order.id
                ? 'Подтверждаем...'
                : order.fulfillment_method === 'PICKUP'
                  ? '✅ Я получил заказ'
                  : '✅ Заказ доставлен'}
            </button>
          )}

          {/* Разрешаем отмену только новых и подтвержденных заказов */}
          {['NEW', 'CONFIRMED'].includes(order.status) && (
            <button
              type="button"
              onClick={() => handleCancelOrder(order.id)}
              disabled={cancellingOrderId !== null}
            >
              {cancellingOrderId === order.id ? 'Отменяем заказ...' : 'Отменить заказ'}
            </button>
          )}

          {/* Список блюд внутри конкретного заказа */}
          <h4>Состав заказа:</h4>

          <ul>
            {order.items.map((item) => (
              <li key={item.id}>
                {/* Название блюда на момент покупки */}
                {item.product_name}
                {/* Количество заказанных порций */}
                {' — '}
                {item.quantity} наб.{/* Стоимость позиции */}
                {' — '}
                {item.line_total} ₽{/* Оценивать можно только полученные блюда */}
                {order.status === 'COMPLETED' && (
                  <div className="order-review">
                    <button
                      type="button"
                      onClick={() =>
                        setSelectedReviewItem((prev) => (prev === item.id ? null : item.id))
                      }
                    >
                      {selectedReviewItem === item.id
                        ? 'Закрыть форму'
                        : 'Оставить или изменить отзыв'}
                    </button>

                    {selectedReviewItem === item.id && (
                      <ReviewForm
                        key={item.id}
                        productId={item.product}
                        customerId={order.customer}
                        accessToken={accessToken}
                        onRefreshToken={onRefreshToken}
                        onReviewSaved={onReviewSaved}
                      />
                    )}
                  </div>
                )}
              </li>
            ))}
          </ul>
          <hr />
        </article>
      ))}
    </section>
  )
}

export default OrderHistory
