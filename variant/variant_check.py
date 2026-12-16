import hashlib

def generate_kursovik(year, group, variant):
    seed_string = f"{year}-{group}-{variant}-kursovik"
    hash_int = int(hashlib.md5(seed_string.encode()).hexdigest(), 16)
    
    # Количество заданий в пулах
    TOTAL_GRADE_3 = 25
    TOTAL_GRADE_4 = 25
    TOTAL_GRADE_5 = 30 # Из файла variants-alt.md
    
    # Выбор вариантов (используем разные срезы хэша для независимости)
    task_3 = (hash_int % TOTAL_GRADE_3) + 1
    task_4 = ((hash_int // 100) % TOTAL_GRADE_4) + 1
    task_5 = ((hash_int // 10000) % TOTAL_GRADE_5) + 1
    
    print("="*80)
    print(f"КУРСОВОЙ ПРОЕКТ: Группа {group}, Вариант {variant}")
    print("="*80)
    print("Вам необходимо спроектировать процессор (SoC) и выполнить задание")
    print("в зависимости от оценки, на которую вы претендуете:")
    print("-" * 80)
    print(f"НА ОЦЕНКУ «3»: Написать в машинном коде алгоритм №{task_3} (из пула на 3)")
    print(f"НА ОЦЕНКУ «4»: Написать ассемблер и утилиту №{task_4} (из пула на 4)")
    print(f"НА ОЦЕНКУ «5»: Сделать Hardware Acceleration и игру №{task_5} (из пула на 5)")
    print("="*80)
    print("Дерзайте! Ваш процессор — ваши правила.")

# Введите свои данные сюда
generate_kursovik(year=2026, group="ИУ5И-51Б", variant=25)
