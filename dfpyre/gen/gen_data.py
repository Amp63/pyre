import os

INDENT = ' ' * 4

DATA_PATH = os.path.join(os.path.dirname(__file__), '../data')


def load_data_file(file_name: str):
    path = DATA_PATH + '/' + file_name
    with open(path, 'r') as f:
        return f.read()


def write_generated_code(output_path: str, generated_code: str):
    """
    Writes generated code to `output_path` after making sure it is valid Python.
    A broken file prevents dfpyre (and the generator scripts) from being imported,
    so the existing file is left untouched if the code doesn't compile.
    """
    try:
        compile(generated_code, f'<generated {output_path}>', 'exec')
    except SyntaxError as e:
        error_line = generated_code.split('\n')[e.lineno-1].strip() if e.lineno else ''
        raise SyntaxError(f'Generated code is invalid, so {output_path} was not written: {e.msg} (line {e.lineno}: {error_line})') from e

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(generated_code)
