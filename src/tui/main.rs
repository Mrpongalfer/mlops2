use ratatui::{
    backend::CrosstermBackend,
    layout::{Constraint, Direction, Layout},
    style::{Color, Style},
    widgets::{Block, Borders, List, ListItem},
    Terminal,
};
use crossterm::event::{self, Event, KeyCode};

fn main() -> anyhow::Result<()> {
    let stdout = std::io::stdout();
    let backend = CrosstermBackend::new(stdout);
    let mut term = Terminal::new(backend)?;
    loop {
        term.draw(|f| {
            let size = f.size();
            let chunks = Layout::default()
                .direction(Direction::Vertical)
                .margin(2)
                .constraints([Constraint::Percentage(100)].as_ref())
                .split(size);
            let items = vec![
                ListItem::new("🔧 sca‑faculty   ✅"),
                ListItem::new("🧪 shell‑setup   ✅"),
                ListItem::new("💻 vscode‑bridge   ✅"),
                ListItem::new("📝 scribe   ✅"),
            ];
            let list = List::new(items)
                .block(Block::default().title("Guardian Faculty Dashboard").borders(Borders::ALL))
                .style(Style::default().fg(Color::White));
            f.render_widget(list, chunks[0]);
        })?;
        if event::poll(std::time::Duration::from_millis(200))? {
            if let Event::Key(key) = event::read()? {
                if key.code == KeyCode::Char('q') { break; }
            }
        }
    }
    Ok(())
}
