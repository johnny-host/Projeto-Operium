// Confirmações para ações que alteram dados.
document.querySelectorAll('form[data-confirmar]').forEach(form => {
  form.addEventListener('submit', event => {
    if (!window.confirm(form.dataset.confirmar)) event.preventDefault();
  });
});

// Mostra o modelo do funcionário e libera horários somente em dias de trabalho.
document.querySelectorAll('form[data-escala]').forEach(form => {
  const funcionario = form.querySelector('select[name="funcionario"]');
  const atualizar = () => {
    const tipo = funcionario.selectedOptions[0]?.dataset.jornada;
    form.querySelectorAll('[data-grupo]').forEach(grupo => {
      const mostrar = tipo === '12x36' ? grupo.dataset.grupo === 'plantao' : grupo.dataset.grupo === 'semanal';
      grupo.hidden = !mostrar;
      grupo.querySelectorAll('input, select').forEach(input => input.disabled = !mostrar);
    });
    form.querySelectorAll('[data-dia]').forEach(dia => {
      const situacao = dia.querySelector('[data-situacao]');
      const trabalha = situacao.value === 'trabalho';
      dia.classList.toggle('dia-descanso', !trabalha);
      dia.querySelectorAll('[data-horario]').forEach(input => {
        input.disabled = situacao.disabled || !trabalha;
      });
    });
  };
  funcionario.addEventListener('change', atualizar);
  form.querySelectorAll('[data-situacao]').forEach(select => select.addEventListener('change', atualizar));
  atualizar();
});

document.querySelectorAll('[data-configuracao-divisor]').forEach(configuracao => {
  const modo = configuracao.querySelector('select[name="modo_divisor"]');
  const campos = configuracao.querySelector('[data-divisores-especificos]');
  const atualizar = () => {
    const especifico = modo.value === 'especifico';
    campos.hidden = !especifico;
    campos.querySelectorAll('input').forEach(input => {
      input.disabled = !especifico;
    });
  };
  modo.addEventListener('change', atualizar);
  atualizar();
});
