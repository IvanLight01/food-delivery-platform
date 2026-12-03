// Получаем список доступных блюд из Django
// export позволяет использовать функцию в других файлах
// async означает, что функция может выполнять асинхронные операции
export async function getProducts() {
  // Vite Proxy перенаправит запрос на Django
  const response = await fetch('/api/menu/products/')

  // Проверяем, успешно ли Django обработал запрос
  if (!response.ok) {
    throw new Error('Не удалось загрузить меню')
  }

  // Преобразуем JSON-ответ в JavaScript-массив
  return await response.json()
}

// Получаем список категорий блюд из Django
export async function getCategories() {
  const response = await fetch('/api/menu/categories/')

  // Проверяем результат запроса
  if (!response.ok) {
    throw new Error('Не удалось загрузить категории')
  }

  return await response.json()
}

// Получаем список активных точек самовывоза
export async function getPickupLocations(accessToken) {
  // Запрашиваем адреса из Django через Vite Proxy
  const response = await fetch('/api/orders/pickup-locations/', {
    method: 'GET',
    headers: {
      // API доступен только авторизованным пользователям
      Authorization: `Bearer ${accessToken}`,
    },
  })

  // Если токен истёк, сообщаем вызывающему компоненту
  if (response.status === 401) {
    throw new Error('ACCESS_TOKEN_INVALID')
  }

  // Обрабатываем остальные ошибки сервера
  if (!response.ok) {
    throw new Error('Не удалось загрузить точки самовывоза')
  }

  // Возвращаем список точек из PostgreSQL
  return await response.json()
}

// Отправляем логин и пароль пользователя в Django
export async function loginUser(username, password) {
  // Отправляем POST-запрос на сервер
  const response = await fetch('/api/auth/login/', {
    method: 'POST',

    // Сообщаем Django, что отправляем JSON
    headers: {
      'Content-Type': 'application/json',
    },

    // Превращаем JavaScript-объект в JSON-строку
    body: JSON.stringify({
      username: username,
      password: password,
    }),
  })

  // Если Django вернул ошибку авторизации
  if (!response.ok) {
    throw new Error('Не удалось войти в аккаунт')
  }

  // Возвращаем ответ Django
  return await response.json()
}

// Получаем профиль авторизованного пользователя
export async function getProfile(accessToken) {
  // Отправляем GET-запрос в Django
  const response = await fetch('/api/auth/me/', {
    method: 'GET',

    headers: {
      // Передаём Access Token в заголовке Authorization
      Authorization: `Bearer ${accessToken}`,
    },
  })

  // Проверяем, успешно ли обработан запрос
  if (!response.ok) {
    // HTTP 401 означает, что сервер не принял авторизацию
    if (response.status === 401) {
      throw new Error('ACCESS_TOKEN_INVALID')
    }

    // Остальные HTTP-ошибки обрабатываем отдельно
    throw new Error('Не удалось получить профиль')
  }
  // Преобразуем JSON-ответ Django в объект JavaScript
  return await response.json()
}

// Отправляем запрос на выход из аккаунта
export async function logoutUser(accessToken, refreshToken) {
  // Обращаемся к Django
  const response = await fetch('/api/auth/logout/', {
    method: 'POST',

    headers: {
      // Django проверяет, кто отправляет запрос
      Authorization: `Bearer ${accessToken}`,

      // Указываем формат отправляемых данных
      'Content-Type': 'application/json',
    },

    // Отправляем refresh-токен для отзыва
    body: JSON.stringify({
      refresh: refreshToken,
    }),
  })

  // Проверяем результат запроса
  if (!response.ok) {
    throw new Error('Не удалось выполнить выход из аккаунта')
  }

  // Возвращаем ответ Django
  return await response.json()
}

// Отправляем данные нового пользователя в Django
export async function registerUser(userData) {
  // Отправляем POST-запрос на регистрацию
  const response = await fetch('/api/auth/register/', {
    method: 'POST',

    // Сообщаем серверу, что передаём JSON
    headers: {
      'Content-Type': 'application/json',
    },

    // Превращаем объект JavaScript в JSON-строку
    body: JSON.stringify(userData),
  })

  // Преобразуем JSON-ответ Django в объект JavaScript
  const data = await response.json()

  // Если Django отклонил регистрацию
  if (!response.ok) {
    // Превращаем объект ошибок Django в массив сообщений
    const messages = Object.entries(data).flatMap(([field, errors]) => {
      // Если значение является массивом, оставляем все его ошибки
      // Если нет — превращаем значение в массив из одного элемента
      const errorList = Array.isArray(errors) ? errors : [errors]

      // Добавляем к каждой ошибке название поля
      return errorList.map((error) => `${field}: ${error}`)
    })

    // Объединяем ошибки в одну строку через точку с запятой
    const message = messages.join('; ') || 'Не удалось зарегистрироваться'

    // Создаём ошибку с понятным текстом
    const error = new Error(message)

    // Дополнительно сохраняем ответ Django с ошибками полей
    error.fields = data

    // Передаём ошибку компоненту RegisterForm
    throw error
  }

  // Возвращаем данные зарегистрированного пользователя
  return data
}

// Получаем новый Access Token с помощью Refresh Token
export async function refreshAccessToken(refreshToken) {
  // Отправляем refresh-токен на backend
  const response = await fetch('/api/auth/refresh/', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      refresh: refreshToken,
    }),
  })

  // Если обновление токена не удалось
  if (!response.ok) {
    throw new Error('Не удалось обновить токен авторизации')
  }

  // Возвращаем данные Django с новым access-токеном
  return await response.json()
}

// Отправляем заказ на Django
export async function createOrder(accessToken, orderData, idempotencyKey) {
  const response = await fetch('/api/orders/', {
    method: 'POST',

    headers: {
      // Передаём данные в формате JSON
      'Content-Type': 'application/json',

      // Подтверждаем, что пользователь авторизован
      Authorization: `Bearer ${accessToken}`,

      // Защищаемся от создания одинаковых заказов
      'Idempotency-Key': idempotencyKey,
    },

    // Превращаем объект заказа в JSON-строку
    body: JSON.stringify(orderData),
  })

  // Читаем ответ Django
  const data = await response.json()

  // Если Django отклонил запрос
  if (!response.ok) {
    // 401 понадобится для обновления Access Token
    if (response.status === 401) {
      throw new Error('ACCESS_TOKEN_INVALID')
    }

    // Показываем описание ошибки от Django
    throw new Error(data.detail || JSON.stringify(data) || 'Не удалось оформить заказ')
  }

  // Возвращаем созданный или ранее сохранённый заказ
  return data
}

// Создаём уникальный ключ для нового оформления заказа
export function generateIdempotencyKey() {
  // UUID практически исключает случайное совпадение ключей
  return crypto.randomUUID()
}

// Преобразуем корзину и способ получения в формат Django
export function prepareOrderData(
  cartItems,
  deliveryAddress,
  fulfillmentMethod = 'DELIVERY',
  pickupLocationId = null,
  paymentMethod = 'CASH',
  promoCode = '',
) {
  // Общие данные для доставки и самовывоза и оплаты
  const orderData = {
    fulfillment_method: fulfillmentMethod,
    // Способ оплаты, выбранный покупателем
    payment_method: paymentMethod,

    // Каждый элемент корзины — целый семейный набор
    items: cartItems.map((item) => ({
      product: item.id,
      quantity: item.quantityInCart,
    })),
  }

  if (fulfillmentMethod === 'PICKUP') {
    // Для самовывоза отправляем ID выбранной точки
    orderData.pickup_location = Number(pickupLocationId)
  } else {
    // Для доставки отправляем адрес покупателя
    orderData.delivery_address = deliveryAddress
  }
  // Передаём промокод только при его наличии
  if (promoCode.trim()) {
    orderData.promo_code = promoCode.trim()
  }
  return orderData
}

// Получаем историю заказов авторизованного покупателя
export async function getOrders(accessToken) {
  // Отправляем GET-запрос в Django
  const response = await fetch('/api/orders/', {
    method: 'GET',

    headers: {
      // Передаём JWT для определения покупателя
      Authorization: `Bearer ${accessToken}`,
    },
  })

  // Проверяем результат запроса
  if (!response.ok) {
    // Ошибку 401 будем обрабатывать обновлением Access Token
    if (response.status === 401) {
      throw new Error('ACCESS_TOKEN_INVALID')
    }

    // Другие ошибки передаём вызывающему компоненту
    throw new Error('Не удалось загрузить историю заказов')
  }

  // Преобразуем JSON-ответ Django в массив JavaScript
  return await response.json()
}

// Отменяем заказ текущего пользователя
export async function cancelOrder(accessToken, orderId) {
  const response = await fetch(`/api/orders/${orderId}/cancel/`, {
    method: 'POST',
    headers: {
      // Django проверяет JWT перед отменой заказа
      Authorization: `Bearer ${accessToken}`,
    },
  })

  // Если Access Token истёк, сообщаем об этом вызывающему коду
  if (response.status === 401) {
    throw new Error('ACCESS_TOKEN_INVALID')
  }

  // Обрабатываем другие ошибки, например запрет на отмену
  if (!response.ok) {
    const data = await response.json().catch(() => ({}))

    throw new Error(data.detail || 'Не удалось отменить заказ')
  }

  // Возвращаем ответ Django
  return await response.json()
}

// Повар или администратор изменяет статус заказа
export async function changeOrderStatus(accessToken, orderId, newStatus, cancellationReason) {
  const response = await fetch(`/api/orders/${orderId}/change_status/`, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${accessToken}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      status: newStatus,

      // Причину передаём только при отмене заказа
      ...(newStatus === 'CANCELLED' ? { cancellation_reason: cancellationReason } : {}),
    }),
  })

  if (response.status === 401) {
    throw new Error('ACCESS_TOKEN_INVALID')
  }

  if (!response.ok) {
    const errorData = await response.json()
    throw new Error(errorData.detail || 'Не удалось изменить статус заказа.')
  }

  return response.json()
}

// Повар или администратор подтверждает получение денег
export async function confirmOrderPayment(accessToken, orderId) {
  const response = await fetch(`/api/orders/${orderId}/confirm_payment/`, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${accessToken}`,
    },
  })

  if (response.status === 401) {
    throw new Error('ACCESS_TOKEN_INVALID')
  }

  if (!response.ok) {
    const errorData = await response.json()
    throw new Error(errorData.detail || 'Не удалось подтвердить оплату.')
  }

  return response.json()
}

// Покупатель подтверждает фактическое получение заказа
export async function confirmOrderReceipt(accessToken, orderId) {
  const response = await fetch(`/api/orders/${orderId}/confirm_receipt/`, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${accessToken}`,
    },
  })

  // Если access-токен истёк, вызывающий компонент обновит его
  if (response.status === 401) {
    throw new Error('ACCESS_TOKEN_INVALID')
  }

  if (!response.ok) {
    const errorData = await response.json()
    throw new Error(errorData.detail || 'Не удалось подтвердить получение заказа.')
  }

  // Django возвращает заказ с обновлённым статусом COMPLETED
  return response.json()
}

// Получаем опубликованные отзывы конкретного блюда
export async function getProductReviews(productId) {
  // Передаём ID блюда через параметр запроса
  const response = await fetch(`/api/reviews/?product=${productId}`)

  // Проверяем ответ Django
  if (!response.ok) {
    throw new Error('Не удалось загрузить отзывы')
  }

  // Возвращаем массив отзывов
  return await response.json()
}
// Создаём или редактируем отзыв покупателя
export async function saveReview(accessToken, reviewData, reviewId = null) {
  // Выбираем адрес в зависимости от операции
  const url = reviewId ? `/api/reviews/${reviewId}/` : '/api/reviews/'

  const response = await fetch(url, {
    // POST — создание, PATCH — редактирование
    method: reviewId ? 'PATCH' : 'POST',

    headers: {
      Authorization: `Bearer ${accessToken}`,
      'Content-Type': 'application/json',
    },

    body: JSON.stringify(reviewData),
  })

  // Если токен истёк, потребуется его обновление
  if (response.status === 401) {
    throw new Error('ACCESS_TOKEN_INVALID')
  }

  // Получаем ответ Django
  const data = await response.json().catch(() => ({}))

  // Обрабатываем ошибки сервера
  if (!response.ok) {
    const message = Object.values(data).flat().join('; ')

    throw new Error(message || 'Не удалось сохранить отзыв')
  }

  return data
}

// Предварительно проверяем промокод через Django
export async function checkPromoCode(accessToken, promoCode, cartItems) {
  const response = await fetch('/api/promotions/check/', {
    method: 'POST',

    headers: {
      Authorization: `Bearer ${accessToken}`,
      'Content-Type': 'application/json',
    },

    body: JSON.stringify({
      // Убираем лишние пробелы из промокода
      promo_code: promoCode.trim(),

      // Передаём только ID блюд и их количество
      items: cartItems.map((item) => ({
        product: item.id,
        quantity: item.quantityInCart,
      })),
    }),
  })

  // Сообщаем компоненту, что JWT нужно обновить
  if (response.status === 401) {
    throw new Error('ACCESS_TOKEN_INVALID')
  }

  // Получаем ответ Django
  const data = await response.json()

  // Обрабатываем ошибки проверки промокода
  if (!response.ok) {
    const message = Object.values(data).flat().join('; ')

    throw new Error(message || 'Не удалось проверить промокод')
  }

  // Возвращаем скидку и рассчитанную сервером стоимость
  return data
}

// Получаем историю переписки конкретного заказа
export async function getOrderMessages(accessToken, orderId) {
  const response = await fetch(`/api/orders/${orderId}/messages/`, {
    method: 'GET',
    headers: {
      Authorization: `Bearer ${accessToken}`,
    },
  })

  // Если JWT истёк, потребуется обновление токена
  if (response.status === 401) {
    throw new Error('ACCESS_TOKEN_INVALID')
  }

  const data = await response.json()

  // Проверяем результат запроса
  if (!response.ok) {
    throw new Error(data.detail || 'Не удалось загрузить переписку')
  }

  return data
}

// Отправляем текстовое сообщение или фотографию
export async function sendOrderMessage(accessToken, orderId, text, image = null) {
  // FormData позволяет отправлять текст и файлы в одном HTTP-запросе
  //для передачи фотографий удобнее использовать FormData
  const formData = new FormData()

  // Добавляем текст, если он присутствует
  if (text.trim()) {
    formData.append('text', text.trim())
  }

  // Добавляем фотографию, если пользователь её выбрал
  if (image) {
    formData.append('image', image)
  }

  const response = await fetch(`/api/orders/${orderId}/messages/`, {
    method: 'POST',

    headers: {
      Authorization: `Bearer ${accessToken}`,
    },

    // Отправляем данные формы вместо JSON
    body: formData,
  })

  if (response.status === 401) {
    throw new Error('ACCESS_TOKEN_INVALID')
  }

  const data = await response.json()

  if (!response.ok) {
    const message = Object.values(data).flat().join('; ')

    throw new Error(message || 'Не удалось отправить сообщение')
  }

  return data
}

// Получаем фотографию через защищённый API
export async function getOrderMessageImage(accessToken, imageUrl) {
  const response = await fetch(imageUrl, {
    method: 'GET',
    headers: {
      Authorization: `Bearer ${accessToken}`,
    },
  })

  if (response.status === 401) {
    throw new Error('ACCESS_TOKEN_INVALID')
  }

  if (!response.ok) {
    throw new Error('Не удалось загрузить фотографию')
  }

  // Получаем двоичные данные изображения
  const blob = await response.blob()

  return blob
}
