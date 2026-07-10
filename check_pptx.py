import ast
for f in ['backend/utils/pptx_generator.py','backend/utils/portfolio_pptx.py']:
    try:
        ast.parse(open(f, encoding='utf-8').read())
        print(f'OK  {f}')
    except SyntaxError as e:
        print(f'ERR {f}: {e}')
