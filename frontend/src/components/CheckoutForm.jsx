import { useEffect, useRef, useState } from 'react' // useRef позволяет хранить значение между рендерами
import {
  prepareOrderData,
  createOrder,
  generateIdempotencyKey,
  getPickupLocations,
} from '../services/api'

// Получаем корзину и токен от родительского App
function CheckoutForm({ cartItems, accessToken, onOrderSuccess, onRefreshToken }) {
  // Храним адрес, который вводит покупатель
  const [deliveryAddress, setDeliveryAddress] = useState('')
  // Способ получения заказа: доставка или самовывоз
  const [fulfillmentMethod, setFulfillmentMethod] = useState('DELIVERY')
  // Способ оплаты, выбранный покупателем
  const [paymentMethod, setPaymentMethod] = useState('CASH')
  // Список активных точек самовывоза
  const [pickupLocations, setPickupLocations] = useState([])
  // ID выбранной покупателем точки
  const [selectedPickupId, setSelectedPickupId] = useState('')
  // Состояние загрузки точек
  const [isLoadingPickup, setIsLoadingPickup] = useState(false)
  // Ошибка загрузки точек
  const [pickupError, setPickupError] = useState('')
  // Выполняется ли сейчас отправка заказа
  const [isSubmitting, setIsSubmitting] = useState(false)
  // Сообщение об успешном оформлении или ошибке
  const [message, setMessage] = useState('')
  // Храним ключ текущей попытки оформления заказа
  // null означает, что ключ ещё не создан
  const idempotencyKeyRef = useRef(null)
  // Запоминаем данные, для которых создали ключ
  const orderPayloadRef = useRef(null)
  // Был ли заказ успешно оформлен
  const [isOrderSuccessful, setIsOrderSuccessful] = useState(false)
  // Сохраняем данные успешного заказа для экрана подтверждения
  const [completedOrder, setCompletedOrder] = useState(null)

  // Считаем стоимость всех семейных наборов в корзине
  const totalPrice = cartItems.reduce((total, item) => {
    return total + Number(item.price) * item.quantityInCart
  }, 0)

  // После успешного заказа ждём, когда покупатель соберёт новую корзину
  useEffect(() => {
    // Если прежний заказ завершён и появились новые товары
    if (isOrderSuccessful && cartItems.length > 0) {
      // Разрешаем оформить следующий заказ
      setIsOrderSuccessful(false)
      setCompletedOrder(null)
      // Убираем сообщение о предыдущем заказе
      setMessage('')

      // Сбрасываем ключ предыдущего заказа
      idempotencyKeyRef.current = null
      orderPayloadRef.current = null
    }
  }, [cartItems, isOrderSuccessful])

  // Загружаем точки, когда покупатель выбирает самовывоз
  useEffect(() => {
    if (fulfillmentMethod !== 'PICKUP') return

    if (!accessToken) {
      setPickupLocations([])
      setPickupError('Войдите в аккаунт, чтобы выбрать точку самовывоза')
      return
    }

    let cancelled = false

    async function loadPickupLocations() {
      setIsLoadingPickup(true)
      setPickupError('')

      try {
        let locations

        try {
          // Первая попытка с текущим JWT
          locations = await getPickupLocations(accessToken)
        } catch (error) {
          if (error.message !== 'ACCESS_TOKEN_INVALID') {
            throw error
          }

          // Если токен истёк, обновляем его и повторяем запрос
          const newToken = await onRefreshToken()
          locations = await getPickupLocations(newToken)
        }

        if (!cancelled) {
          setPickupLocations(locations)
        }
      } catch (error) {
        if (!cancelled) {
          setPickupLocations([])
          setPickupError(error.message)
        }
      } finally {
        if (!cancelled) {
          setIsLoadingPickup(false)
        }
      }
    }

    loadPickupLocations()

    // Не обновляем состояние после переключения или закрытия формы
    return () => {
      cancelled = true
    }
  }, [fulfillmentMethod, accessToken, onRefreshToken])

  // Обрабатываем нажатие кнопки «Оформить заказ»
  // Асинхронный обработчик оформления заказа
  async function handleSubmit(event) {
    // Отменяем стандартную отправку HTML-формы
    event.preventDefault()

    // Без авторизации заказ оформлять нельзя
    if (!accessToken) {
      alert('❌ Сначала войдите в аккаунт, чтобы оформить заказ')
      return
    }
    // Проверяем, есть ли блюда в корзине
    if (cartItems.length === 0) {
      // Показываем сообщение без запроса к Django
      setMessage('❌ Добавьте хотя бы одно блюдо в корзину')
      return
    }
    // Преобразуем корзину и адрес в формат Django
    // Убираем пробелы в начале и конце адреса
    const cleanAddress = deliveryAddress.trim()

    // Проверяем, что адрес не состоит только из пробелов
    // Адрес обязателен только для доставки
    if (fulfillmentMethod === 'DELIVERY' && !cleanAddress) {
      setMessage('❌ Укажите корректный адрес доставки')
      return
    }

    // Для самовывоза обязательно выбрать точку выдачи
    if (fulfillmentMethod === 'PICKUP' && !selectedPickupId) {
      setMessage('❌ Выберите точку самовывоза')
      return
    }

    // Подготавливаем заказ с очищенным адресом
    const orderData = prepareOrderData(
      cartItems,
      cleanAddress,
      fulfillmentMethod,
      selectedPickupId,
      paymentMethod,
    )
    // Превращаем данные заказа в строку для сравнения
    const currentPayload = JSON.stringify(orderData)

    // Новый заказ или изменились данные — нужен новый ключ
    if (idempotencyKeyRef.current === null || orderPayloadRef.current !== currentPayload) {
      idempotencyKeyRef.current = generateIdempotencyKey()

      // Запоминаем данные, соответствующие новому ключу
      orderPayloadRef.current = currentPayload
    }
    // Получаем ключ текущей попытки оформления заказа
    const idempotencyKey = idempotencyKeyRef.current

    // Пока проверяем только наличие ключа, не показывая его целиком
    console.log('Ключ заказа создан:', Boolean(idempotencyKey))

    // Не отправляем ещё один запрос, пока предыдущий обрабатывается
    if (isSubmitting) {
      return
    }

    try {
      // Блокируем кнопку и очищаем предыдущее сообщение
      setIsSubmitting(true)
      setMessage('⏳ Оформляем заказ...')

      // Переменная для результата создания заказа
      let order

      try {
        // Первая попытка — с текущим Access Token
        order = await createOrder(accessToken, orderData, idempotencyKey)
      } catch (err) {
        // Если ошибка не связана с JWT, передаём её во внешний catch
        if (err.message !== 'ACCESS_TOKEN_INVALID') {
          throw err
        }

        // Получаем новый Access Token через Refresh Token
        const newAccessToken = await onRefreshToken()

        // Повторяем запрос с новым токеном,
        // но обязательно с тем же Idempotency-Key
        order = await createOrder(newAccessToken, orderData, idempotencyKey)
      }

      // Django подтвердил создание или возврат существующего заказа

      // Сохраняем заказ до очистки корзины
      setCompletedOrder(order)
      setMessage(`✅ Заказ №${order.id} успешно оформлен!`)
      // Django подтвердил заказ — запрещаем повторное оформление
      setIsOrderSuccessful(true)
      // Очищаем корзину только после подтверждения заказа Django
      onOrderSuccess()
    } catch (err) {
      // Показываем ошибку, если заказ не удалось оформить
      setMessage(`❌ ${err.message}`)
    } finally {
      // Разблокируем кнопку после завершения запроса
      setIsSubmitting(false)
    }
  }

  // После успешного оформления показываем отдельный экран
  if (completedOrder) {
    const isPickup = completedOrder.fulfillment_method === 'PICKUP'

    return (
      <section className="checkout-success">
        <div className="checkout-success-icon">✓</div>

        <h2>Заказ №{completedOrder.id} оформлен!</h2>

        <p>Спасибо за заказ! Мы скоро приступим к его обработке.</p>

        <div className="checkout-success-details">
          <div>
            <span>Способ получения</span>
            <strong>{isPickup ? '🏠 Самовывоз' : '🚚 Доставка'}</strong>
          </div>

          {/* Выбранный способ оплаты */}
          <div>
            <span>Способ оплаты</span>
            <strong>
              {completedOrder.payment_method === 'CARD'
                ? '💳 Картой при получении'
                : '💵 Наличными при получении'}
            </strong>
          </div>

          {/* Оплата ещё не получена */}
          <div>
            <span>Статус оплаты</span>
            <strong>
              {completedOrder.payment_status === 'PAID' ? 'Оплачен' : 'Ожидает оплаты'}
            </strong>
          </div>

          <div>
            <span>Стоимость заказа</span>
            <strong>{Number(completedOrder.total_price).toFixed(2)} ₽</strong>
          </div>

          <div>
            <span>Адрес получения</span>
            <strong>
              {isPickup ? completedOrder.pickup_address_snapshot : completedOrder.delivery_address}
            </strong>
          </div>
        </div>

        <p className="checkout-success-note">Информация о заказе сохранена в истории заказов.</p>
      </section>
    )
  }

  return (
    <section>
      <h2>Оформление заказа</h2>

      {/* Состав заказа перед подтверждением */}
      <div className="checkout-summary">
        <h3>Ваш заказ</h3>

        {cartItems.map((item) => (
          <div className="checkout-summary-item" key={item.id}>
            <span>
              {item.name} × {item.quantityInCart}
            </span>

            <strong>{(Number(item.price) * item.quantityInCart).toFixed(2)} ₽</strong>
          </div>
        ))}

        <div className="checkout-summary-total">
          <span>Итого за блюда</span>
          <strong>{totalPrice.toFixed(2)} ₽</strong>
        </div>
      </div>

      {/* Показываем сообщение, только если оно не пустое */}
      {message && <p role="status">{message}</p>}
      <form onSubmit={handleSubmit}>
        {/* Выбор способа получения заказа */}
        <fieldset className="fulfillment-method">
          <legend>Как хотите получить заказ?</legend>

          <label>
            <input
              type="radio"
              name="fulfillmentMethod"
              value="DELIVERY"
              checked={fulfillmentMethod === 'DELIVERY'}
              onChange={() => setFulfillmentMethod('DELIVERY')}
            />
            🚚 Доставка
          </label>

          <label>
            <input
              type="radio"
              name="fulfillmentMethod"
              value="PICKUP"
              checked={fulfillmentMethod === 'PICKUP'}
              onChange={() => setFulfillmentMethod('PICKUP')}
            />
            🏠 Самовывоз
          </label>
        </fieldset>
        {/* Поле зависит от выбранного способа получения */}
        {fulfillmentMethod === 'DELIVERY' ? (
          <>
            <label htmlFor="delivery-address">Адрес доставки</label>
            <input
              id="delivery-address"
              type="text"
              value={deliveryAddress}
              onChange={(event) => setDeliveryAddress(event.target.value)}
              placeholder="Улица, дом, квартира"
              required
            />
          </>
        ) : (
          <div className="pickup-selection">
            <label htmlFor="pickup-location">Точка самовывоза</label>
            <select
              id="pickup-location"
              value={selectedPickupId}
              onChange={(event) => setSelectedPickupId(event.target.value)}
              disabled={isLoadingPickup || pickupLocations.length === 0}
              required
            >
              <option value="">
                {isLoadingPickup ? 'Загружаем точки...' : 'Выберите точку самовывоза'}
              </option>

              {pickupLocations.map((location) => (
                <option key={location.id} value={location.id}>
                  {location.name} — {location.address}
                </option>
              ))}
            </select>

            {pickupError && <p role="alert">{pickupError}</p>}

            {!isLoadingPickup && !pickupError && pickupLocations.length === 0 && (
              <p>Сейчас нет доступных точек самовывоза.</p>
            )}
          </div>
        )}{' '}
        {/* Выбор способа оплаты */}
        <fieldset className="fulfillment-method">
          <legend>Способ оплаты</legend>

          <label>
            <input
              type="radio"
              name="paymentMethod"
              value="CASH"
              checked={paymentMethod === 'CASH'}
              onChange={() => setPaymentMethod('CASH')}
            />
            💵 Наличными при получении
          </label>

          <label>
            <input
              type="radio"
              name="paymentMethod"
              value="CARD"
              checked={paymentMethod === 'CARD'}
              onChange={() => setPaymentMethod('CARD')}
            />
            💳 Картой при получении
          </label>
        </fieldset>
        {/* Кнопка оформления заказа */}
        <button
          type="submit"
          disabled={
            isSubmitting ||
            isOrderSuccessful ||
            (fulfillmentMethod === 'PICKUP' && (isLoadingPickup || pickupLocations.length === 0))
          }
        >
          {isSubmitting
            ? 'Оформляем заказ...'
            : isOrderSuccessful
              ? 'Заказ оформлен'
              : 'Оформить заказ'}
        </button>{' '}
      </form>
    </section>
  )
}

export default CheckoutForm
